"""W16 part 4b: in token mode every GET that returns store content is gated; the rest are listed.

WHAT IS HELD
    G1   Marker content is planted in every channel W16's spec measured (E15) and in the one part 4b found: three
         claims, one with a relation outside the vocabulary; three turns that retrieve them, with a question and an
         answer carrying markers; two KAIROS cycles between them, each sealing a snapshot block (a cycle's result
         names the curiosity pass's top concepts and a block's fingerprint the graph's hubs, which E15's probe, running
         no cycle, never saw); a duplicate candidate; a pending web search; and a relation trail between two planted
         relations. With the token, every store-content read answers with a marker (the plants reach each channel).
         Then every GET route of the app's own (none with a path parameter: those are all gated, and S3 and S4 call
         them) is called with no token and no cookie. No answer may carry a marker. A route that answers 401 is gated.
         Each open route must be in DELIBERATELY_OPEN (`tests/test_bind_conditional_routes.py`), which gives its
         reason, and every entry there must be open. The population is printed; zero fails.
    Witnesses: planted open routes that read the store's claims and the event ring are named; a planted route open
         but missing from DELIBERATELY_OPEN is named; a gated planted route is not; a population of zero fails.
WHAT IS NOT HELD
    Store content in a state the plants do not reach (each new channel is planted here when it is built). A route
    whose answer encodes a marker (base64, a hash), which is not store content as a reader sees it. Proxy mode, where
    every path but /health and /healthz needs the proxy's identity (tests/test_w4_identity.py).
"""
from __future__ import annotations

import time

import pytest

from tests._tracked import built_console_script

TOKEN = "w16-g-token"
MARKERS = {"subject": "zqxsubjectmarker", "object": "zqxobjectmarker", "kind": "zqxkindmarker",
           "relation": "zqxrelmarker", "query": "zqxquerymarker", "answer": "zqxanswermarker",
           "dedup": "zqxdedupmarker", "search": "zqxsearchmarker", "trail": "zqxtrailmarker"}


class _Stub:
    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        yield f"The {MARKERS['subject']} is near the {MARKERS['object']}; {MARKERS['answer']}."

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    """The app, with marker content in every channel, and a client that carries no token and no cookie."""
    from fastapi.testclient import TestClient
    from backend.kb.deduplicator import DuplicateCandidate
    from backend.kb.granularity import Granularity
    from backend.server import create_app, create_services
    env = pytest.MonkeyPatch()
    tmp = tmp_path_factory.mktemp("w16_g")
    env.setenv("NEXUS_API_TOKEN", TOKEN)
    env.setenv("NEXUS_CALIBRATION_LOG", str(tmp / "cal.jsonl"))
    services = create_services(kb_db_path=tmp / "kb.db", chroma_dir=tmp / "chroma", eval_log_path=tmp / "m.jsonl",
                               archive_db_path=tmp / "a.db", snapshots_dir=tmp / "snap", provider=_Stub())
    app = create_app(services)
    gran = sorted(Granularity.all())[0]
    for relation, obj in (("contains", MARKERS["object"]), ("is_a", MARKERS["kind"]),
                          (MARKERS["relation"], "zqxrelobjectmarker")):
        services.store.add(MARKERS["subject"], relation, obj, weight=0.9, tier=1, granularity=gran,
                           source="human_assertion")
    auth = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(app) as client:
        for step in (f"What about the {MARKERS['subject']} and the {MARKERS['query']}?", "cycle",
                     f"Tell me about {MARKERS['subject']}", "cycle", f"More on {MARKERS['kind']}"):
            if step == "cycle":
                r = client.post("/kairos/cycle?force_snapshot=true", headers=auth)
            else:
                r = client.post("/chat", json={"message": step}, headers=auth)
            assert r.status_code == 200, (step, r.text[:300])
        # After the cycles, which rescan duplicates and lay trails over what they find.
        a, b = ({"id": n, "subject": MARKERS["dedup"], "relation": "contains", "object": "x"} for n in (1, 2))
        services.last_dedup_candidates = [DuplicateCandidate(a, b, 0.97, "a", "a near duplicate")]
        asked = next(t for t in services.store.all() if t.subject == MARKERS["subject"])
        services.kairos.label_asker.note(asked.id, time.time())                     # UF-1: a question nobody answered
        services.search_consents[f"{MARKERS['search']} latest news"] = object()
        services.trails.conn.execute(
            "INSERT INTO relation_trails (rel_a, rel_b, event_count, recurrence_count, last_counted_at, "
            "first_seen_ts, last_seen_ts) VALUES (?, ?, 9, 9, 0, 0, 0)", (MARKERS["trail"], MARKERS["relation"]))
        services.trails.conn.commit()
        client.headers.pop("Authorization", None)
        yield app, client
    env.undo()


def answers(app, client, headers: "dict | None" = None) -> "tuple[dict, list]":
    """({open path: the markers its answer carries}, [gated paths]) over every GET route without a path parameter,
    and the console's asset route, its parameter the built script's name."""
    found, gated = {}, []
    for route in app.routes:
        path = getattr(route, "path", "")
        url = path.replace("{asset}", built_console_script()) if "{asset}" in path else path
        if "GET" not in (getattr(route, "methods", None) or ()) or "{" in url:
            continue
        client.cookies.clear()
        r = client.get(url, headers=headers or {})
        if r.status_code == 401:
            gated.append(path)
            continue
        found[path] = sorted(name for name, marker in MARKERS.items() if marker in r.text)
    return found, sorted(gated)


def content_failures(found: dict, gated: list, deliberately_open) -> list:
    print(f"\nG1 population: {len(found) + len(gated)} GET route(s): {len(found)} open, {len(gated)} gated")
    if not found and not gated:
        return ["a population of zero fails"]
    failures = [f"{path} is open and answers with store content: {names}" for path, names in found.items() if names]
    failures += [f"{path} is open and not in DELIBERATELY_OPEN" for path in sorted(found) if path not in deliberately_open]
    failures += [f"{path} is in DELIBERATELY_OPEN and not open" for path in sorted(deliberately_open) if path not in found]
    return failures


def test_g1_the_plants_reach_every_store_content_read(planted):
    """Non-vacuity: with the token, each store-content read answers with a marker, so a gate that holds is a gate
    on something."""
    from tests.test_auth_coverage import STORE_CONTENT_READS
    app, client = planted
    found, gated = answers(app, client, {"Authorization": f"Bearer {TOKEN}"})
    reached = {path: found.get(path) for path in STORE_CONTENT_READS}
    print(f"\nG1 with the token: {reached}")
    assert not gated, f"refused with the token: {gated}"
    assert all(reached.values()), {p: names for p, names in reached.items() if not names}


def test_g1_no_open_get_answers_with_store_content_and_every_open_get_is_listed(planted):
    from tests.test_bind_conditional_routes import DELIBERATELY_OPEN
    app, client = planted
    found, gated = answers(app, client)
    print(f"G1 open: {sorted(found)}")
    print(f"G1 gated: {gated}")
    assert content_failures(found, gated, DELIBERATELY_OPEN) == []


def test_g1_witness_open_routes_that_read_the_store_are_named(planted):
    from fastapi import Depends
    from fastapi.testclient import TestClient
    from backend.server import require_token
    app, _client = planted
    services = app.state.services

    @app.get("/planted/claims")
    async def planted_claims():
        return [[t.subject, t.relation, t.object] for t in services.store.search_terms([MARKERS["subject"]])]

    @app.get("/planted/ring")
    async def planted_ring():
        return services.recent_events[-50:]

    @app.get("/planted/gated", dependencies=[Depends(require_token)])
    async def planted_gated():
        return services.recent_events[-50:]
    extra = {"/planted/claims", "/planted/ring", "/planted/gated"}
    try:
        client = TestClient(app)
        client.headers.pop("Authorization", None)
        found, gated = answers(app, client)
        failures = content_failures(found, gated, set(found) - {"/planted/ring"})
        claims = [f for f in failures if f.startswith("/planted/claims is open and answers with store content: ")]
        ring = [f for f in failures if f.startswith("/planted/ring is open and answers with store content: ")]
        assert claims and "subject" in claims[0] and "object" in claims[0], failures
        assert ring and "query" in ring[0] and "answer" in ring[0], failures
        assert "/planted/ring is open and not in DELIBERATELY_OPEN" in failures, failures
        assert "/planted/gated" in gated and not any("/planted/gated" in f for f in failures), failures
    finally:
        app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", "") not in extra]


def test_g1_witness_a_population_of_zero():
    assert content_failures({}, [], set()) == ["a population of zero fails"]

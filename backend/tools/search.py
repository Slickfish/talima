"""Phase 10a — SearXNG-backed web search tool (Law 3 gated).

The agent surfaces a search proposal when EITHER:
  - the user query contains a temporal keyword (latest, current, today, …), OR
  - cortex propagation density falls below 0.15 (knowledge-gap pressure,
    arch §10.1 "Knowledge Gap" trigger).

The proposal goes to the UI; the user clicks "search"; the loop calls
WebSearchTool.search(query, confirmed=True). Without confirmed=True the
method raises SearchRefused — no network packet ever leaves the box on a
trigger alone.

Default endpoint is a self-hosted SearXNG at http://localhost:8888 so the
privacy-preserving default doesn't talk to a third party. Override via
SEARXNG_URL env var.
"""
from __future__ import annotations

import ipaddress
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import urlsplit

from backend.memory import actions as _actions   # W10b: the recorder owns the network

logger = logging.getLogger("nexus.tools.search")


# --------------- triggers ---------------

TEMPORAL_KEYWORDS: frozenset[str] = frozenset({
    "latest", "current", "today", "recent", "news",
})

GAP_DENSITY_THRESHOLD: float = 0.15   # arch §10.1


_WORD_RE = re.compile(r"[a-z][a-z0-9_]+")


def _tokenise(text: str) -> set[str]:
    return set(_WORD_RE.findall((text or "").lower()))


def should_trigger_search(
    query: str,
    *,
    gap_density: float | None = None,
) -> bool:
    """True iff the agent should propose a web search to the user.

    The function never fires the search itself — it only decides whether to
    surface the proposal. Confirmation gating happens in WebSearchTool.search().
    """
    if TEMPORAL_KEYWORDS & _tokenise(query):
        return True
    if gap_density is not None and gap_density < GAP_DENSITY_THRESHOLD:
        return True
    return False


# --------------- Law 3 gate ---------------

class SearchRefused(RuntimeError):
    """Raised when a search is invoked without explicit confirmation."""


LEAVE_KEPT_FOR = 600.0      # seconds that a person's leave waits for its turn


@dataclass(frozen=True)
class Leave:
    """CM-6 — a person's leave for one search, for exactly the words it is kept under. `with_search`: it was given for a turn
    that names those words as what to search for, and a turn that only asks them does not spend it."""
    until: float
    with_search: bool = False


def give_leave(leaves: dict, words: str, *, with_search: bool = False) -> None:
    leaves[words] = Leave(time.monotonic() + LEAVE_KEPT_FOR, with_search)


def _stands(leave) -> bool:
    return time.monotonic() < leave.until if isinstance(leave, Leave) else bool(leave)


def standing_leaves(leaves: dict) -> list:
    """The words that a leave waits for, without those that have lapsed."""
    return [words for words, leave in list(leaves.items()) if _stands(leave)]


def take_leave(leaves: "dict | None", words: str, *, named: bool) -> bool:
    """Use up the leave for these words, if there is one: two turns at once cannot both. `named`: the turn names them as what
    to search for."""
    if not leaves or (not named and getattr(leaves.get(words), "with_search", False)):
        return False
    return _stands(leaves.pop(words, False))


# --------------- what came back (CM-6) ---------------

#: Why a confirmed search brought nothing, for a person: `SearchResults.why` is one of these, or "" where it brought results.
UNREACHABLE = "unreachable"             # nothing at the engine's address took the connection, or it is no address: nothing was sent
NO_ANSWER = "no_answer"                 # the request went, and no answer to it came
REFUSED_JSON = "refused_json"           # an engine answered, and does not give NEXUS the form it asks for
FAILED = "failed"                       # it answered with another error
NOT_UNDERSTOOD = "not_understood"       # it answered with something that is no search engine's answer
NOT_ANSWERED = "engines_did_not_answer" # it answered, and the engines behind it did not
NO_RESULTS = "no_results"
READY = "ready"
ELSEWHERE = "elsewhere"                 # its address is not on this machine or its network, so it was not asked


_A_NUMBER = re.compile(r"0x[0-9a-f]*|[0-9]+")


def _host(address: str) -> str:
    """The computer that an engine's address names, or "" where it is no address: one begins with http:// or https://."""
    try:
        parts = urlsplit(address)
        _port = parts.port                              # one that is none is found out here
    except ValueError:
        return ""
    return (parts.hostname or "").lower() if parts.scheme in ("http", "https") else ""


def is_near(address: str) -> bool:
    """Whether an address is this machine's or its own network's, told from the address alone: no name is looked up. A name
    with no dot in it is a computer of this network, or a service of compose's; a number is any address, written another way."""
    host = _host(address)
    try:
        at = ipaddress.ip_address(host)
    except ValueError:
        return host != "" and "." not in host and not _A_NUMBER.fullmatch(host)
    return at.is_loopback or at.is_private or at.is_link_local


def where(address: str) -> str:
    """The engine's address as it is told: without a name and a password that were written into it."""
    return _actions.target_of(address).rstrip("/") if _host(address) else "an address that cannot be read"


def _why_not(error: Exception) -> str:
    if isinstance(error, _actions.HTTPStatusError):
        return REFUSED_JSON if error.response.status_code == 403 else FAILED
    if isinstance(error, (*_actions.NOT_SENT, UnicodeEncodeError)):     # the second: words that no request can hold
        return UNREACHABLE
    return NO_ANSWER if isinstance(error, (_actions.HTTPError, OSError)) else NOT_UNDERSTOOD


def _said_of(error: Exception) -> str:
    """What went wrong, without the address it was asked at: the words are in it."""
    if isinstance(error, _actions.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    said = f"{type(error).__name__}: {error}"
    return type(error).__name__ if "://" in said or isinstance(error, ValueError) else said


def silent_engines(data: dict) -> "list[str]":
    """The engines behind SearXNG that did not answer, each with its reason, as its answer names them."""
    out, named = [], data.get("unresponsive_engines")
    for one in named if isinstance(named, list) else []:
        name, why = (list(one) + ["", ""])[:2] if isinstance(one, (list, tuple)) else (one, "")
        out.append(f"{name} ({why})" if why else str(name))
    return out


# --------------- result shape ---------------

@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    engine: str = ""

    def to_dict(self) -> dict:
        return {
            "title":   self.title,
            "url":     self.url,
            "snippet": self.snippet,
            "engine":  self.engine,
        }


class SearchResults(list):
    """What one search brought, and where it brought nothing, why. It is this search's own: two at once do not tell each
    other's (CM-6)."""
    why: str = ""
    error: str = ""
    silent: tuple = ()


def nothing_from(results) -> "tuple[str, list]":
    """(why this search brought nothing, which engines behind it did not answer). ("", []) where it brought something, and where
    nobody said why. It reads no result."""
    return ("", []) if results else (getattr(results, "why", ""), list(getattr(results, "silent", ())))


def nothing_came(why: str, *, error: str = "", silent=()) -> SearchResults:
    none = SearchResults()
    none.why, none.error, none.silent = why, error, tuple(silent)
    return none


# --------------- network call (mockable seam for tests) ---------------

async def fetch_json(
    url: str,
    params: dict,
    *,
    timeout: float = 10.0,
    headers: dict | None = None,
    store=None,
    trigger=None,
) -> dict:
    """Single GET → JSON, sent as a recorded runtime action (W10b): its row is
    written before it leaves, or it is not sent (`ActionNotRecorded`).
    Module-level so tests can monkeypatch it without touching the transport."""
    r = await _actions.recorded_get(store, kind="web_search", url=url, params=params, headers=headers,
                                    timeout=timeout, trigger=trigger)
    r.raise_for_status()
    return _actions.json_of(r)


# --------------- tool ---------------

class WebSearchTool:
    """Thin SearXNG wrapper. One method, one contract:
    `search(query, confirmed=True) -> list[SearchResult]`."""

    # The compiled fallback. It used to be `os.getenv("SEARXNG_URL", ...)`
    # evaluated in the class body, which runs at import — before
    # `load_env_files()` — so `SEARXNG_URL` in `.env` was silently ignored and
    # every instance took the default. The env read moved into `__init__`.
    DEFAULT_URL    = "http://localhost:8888"
    DEFAULT_HEADERS = {
        "User-Agent": "NEXUS/0.10 (+local synthetic cortex; SearXNG client)",
    }
    TIMEOUT = 10.0              # seconds a search may take to connect, and to answer

    def __init__(self, base_url: str | None = None, *, store=None):
        # Precedence unchanged: an explicit argument still wins over the
        # environment, which now wins over the compiled default.
        self.base_url = (base_url
                         or os.getenv("SEARXNG_URL")
                         or self.DEFAULT_URL).rstrip("/")
        # H.3b — declared loss (I-6), as an ADDITIVE side-channel.
        #
        # `search()` returns [] on HTTPError/OSError, which two Packet 10a
        # sentinels pin as the fails-soft contract
        # (test_search_handles_network_failure_gracefully and
        # ...http_status_failure_gracefully). Making it raise would break
        # both — a real contract change, and one the packet said to report
        # rather than perform. So the failure is recorded here instead: the
        # return type is unchanged, both sentinels stay green, and the
        # endpoint can finally distinguish "the search service is
        # unreachable" from "there were no results".
        #
        # Before this, /search/execute's own error handler (server.py:842)
        # was UNREACHABLE — the tool swallowed the exception first — so the
        # endpoint returned {"count": 0} for both cases identically.
        self.last_error: str = ""   # of the process's last search: `SearchResults` holds each one's own
        self.store = store          # W10b — where each search is recorded as an action

    async def engine_state(self, *, trigger) -> str:
        """CM-6 — whether a search engine is set up here: READY, REFUSED_JSON, UNREACHABLE, NO_ANSWER, FAILED, NOT_UNDERSTOOD or
        ELSEWHERE. An engine that is not near is asked nothing: nothing leaves this machine's own network that a person did not
        confirm. An address that is none is nobody's to ask.

        It asks for the search page in JSON and names no words: nothing of the person's is in it. SearXNG answers 400 (there is
        nothing to look for) where it gives JSON and 403 where it does not, and asks no engine anything. Recorded like every
        request that NEXUS sends."""
        if not _host(self.base_url):
            return UNREACHABLE
        if not is_near(self.base_url):
            return ELSEWHERE
        try:
            got = await _actions.recorded_get(self.store, kind="engine_check", url=f"{self.base_url}/search", params={"format": "json"},
                                              headers=dict(self.DEFAULT_HEADERS), timeout=3.0, trigger=trigger)
        except (_actions.HTTPError, *_actions.NOT_SENT, OSError) as e:
            return _why_not(e)
        if got.status_code == 403:
            return REFUSED_JSON
        if got.status_code == 429 or got.status_code >= 500:
            return FAILED
        return READY if got.status_code in (200, 400) and "json" in got.headers.get("content-type", "") else NOT_UNDERSTOOD

    async def search(
        self,
        query: str,
        *,
        confirmed: bool,
        max_results: int = 10,
        categories: Iterable[str] | None = None,
        trigger=None,
    ) -> SearchResults:
        if not confirmed:
            raise SearchRefused(
                "WebSearchTool.search requires confirmed=True (Law 3 — "
                "external request)"
            )
        # Cleared at the top of every call: a stale reason attached to a later
        # successful search would be worse than none.
        self.last_error = ""
        if not query or not query.strip():
            return SearchResults()
        params: dict[str, object] = {"q": query.strip(), "format": "json"}
        if categories:
            params["categories"] = ",".join(categories)
        try:
            data = await fetch_json(
                f"{self.base_url}/search", params,
                headers=dict(self.DEFAULT_HEADERS), timeout=self.TIMEOUT,
                store=self.store, trigger=trigger,           # W10b: an unrecorded search is never sent
            )
            if not isinstance(data, dict) or not isinstance(data.get("results"), list):
                raise ValueError("no search engine's answer")
        except (_actions.HTTPError, *_actions.NOT_SENT, OSError, ValueError) as e:
            why, self.last_error = _why_not(e), _said_of(e)
            logger.warning("web search failed (%s): %s", where(self.base_url), self.last_error)
            return nothing_came(why, error=self.last_error)
        out: list[SearchResult] = []
        for r in data["results"][:max_results]:
            if not isinstance(r, dict):
                continue
            title, url, snippet, engine = (str(r.get(key) or "").strip() for key in ("title", "url", "content", "engine"))
            if title and url:
                out.append(SearchResult(title=title, url=url, snippet=snippet, engine=engine))
        if out:
            return SearchResults(out)
        silent = silent_engines(data)
        return nothing_came(NOT_ANSWERED if silent else NO_RESULTS, silent=silent)

    def proposal(self, query: str, *, gap_density: float | None = None) -> dict:
        """Render the non-blocking proposal payload the UI shows for Law 3
        confirmation. Calling this does NOT contact the network."""
        triggered = should_trigger_search(query, gap_density=gap_density)
        reasons = []
        if TEMPORAL_KEYWORDS & _tokenise(query):
            reasons.append("temporal_keyword")
        if gap_density is not None and gap_density < GAP_DENSITY_THRESHOLD:
            reasons.append(f"low_gap_density:{gap_density:.3f}")
        return {
            "tool":         "web_search",
            "endpoint":     self.base_url,
            "query":        query,
            "triggered":    triggered,
            "reasons":      reasons,
            "requires_confirmation": True,   # Law 3 — always
        }

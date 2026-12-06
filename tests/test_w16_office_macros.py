"""W16 part 7a (run/specs/W16.md E32; the mapping's row Restrict Microsoft Office macros): an attached document is
never opened.

The console lets a user attach an image, a PDF or a `.docx`; the browser sends the file as base64 in the turn's
request. NEXUS pins it on the turn's state for one purpose, the image-type check that routes the turn, and drops
it when the turn ends. Nothing decodes it. So a macro, an embedded object or a remote template in a document has
no path by which it could run or be fetched: the row is declared as not applying, and this file is what holds the
declaration.

WHAT IS HELD
    O1  Behaviour, through the real app, for two documents built here (a macro-enabled container with a
        `vbaProject.bin`, an auto-run macro's name and a remote template; a `.docx` with an embedded object), each
        in its own store beside the same turn made without it:
        - the model is sent, byte for byte, the request of the turn without the attachment;
        - nothing of the document reaches what NEXUS keeps or serves: no marker written into its text, its macro,
          its relationships or its embedded object, and no run of its base64, in any value of any row of either
          database (a compressed value read as it decompresses), in any other file under the data folder, in the
          turn's own stream, or in the answer of any GET route;
        - no process is started that the turn without the attachment does not start (the processes a turn
          starts are the environment's readers, `git` and `nvidia-smi`; they are recorded by an audit hook);
        - the loop's state holds no attachment once the turn has ended.
    O2  Every read of `attachments` in the tracked backend is a statement answered for here, with its reason. The
        population is derived by AST and printed; a population of zero fails. A new reader fails until it is
        answered for: a recorded decision, as BD-2's is for a column.
    O3  A tripwire, and no more: no tracked backend module imports one of the document, archive and XML libraries
        named here, by an import statement or by name through `import_module` or `__import__`. A library this
        list does not name passes it. O1 and O2 are what hold the class.
    Witnesses: for O1, the same checks over a turn whose message carries what a document reader would have put
        there (the document's text): each check that looks at content names it, so the detectors are not blind.
        For O2, a planted reader in a planted module, in a form its table does not hold. For O3, a planted import
        in each form.
WHAT IS NOT HELD
    The browser's half: the page reads the file with FileReader and sends it; it does not open it either, and S1
    and S2 hold what scripts the page runs. A reader that reaches the request's attachments without naming them
    (the whole request dumped and searched). A model that is itself handed a document: none is, O1's first check.
    PDF: the same path, the same checks would hold; the row is about Office documents and the fixtures are two.
"""
from __future__ import annotations

import ast
import base64
import io
import json
import sqlite3
import sys
import zipfile
import zlib

import pytest

from tests import _proc
from tests._tracked import REPO, tracked

TOKEN = "w16-office-macros-token"
QUESTION = "What does the attached report say about the quarterly figures?"
ANSWER = "I have no document to read; the stored claims say nothing about quarterly figures."
MARKERS = {
    "the document's text": "zqxdoctextmarker",
    "the macro": "zqxvbamacromarker",
    "the remote template": "zqxremotetemplate.invalid",
    "the embedded object": "zqxoleobjectmarker",
}
TEXT = MARKERS["the document's text"]
PROCESS_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.startfile")
_started: list = []
_watching = [False]


def _audit(event, args):
    if _watching[0] and event in PROCESS_EVENTS:
        _started.append((event, repr(args)[:300]))


sys.addaudithook(_audit)                               # an audit hook cannot be removed: it records only while asked


def _container(parts: dict) -> bytes:
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts.items():
            z.writestr(name, data)
    return held.getvalue()


def macro_document() -> dict:
    """A macro-enabled Word container: its text, a VBA project with an auto-run macro, a remote template."""
    data = _container({
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                               '<Override PartName="/word/document.xml" ContentType="application/vnd.ms-word.'
                               'document.macroEnabled.main+xml"/><Override PartName="/word/vbaProject.bin" '
                               'ContentType="application/vnd.ms-office.vbaProject"/></Types>',
        "word/document.xml": f"<w:document><w:body><w:p><w:r><w:t>{TEXT} quarterly "
                             f"figures rose</w:t></w:r></w:p></w:body></w:document>",
        "word/vbaProject.bin": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + f"Sub AutoOpen() Shell \"{MARKERS['the macro']}\" "
                               f"End Sub".encode("utf-8"),
        "word/_rels/settings.xml.rels": f'<Relationships><Relationship Id="rId1" Type="http://schemas.'
                                        f'openxmlformats.org/officeDocument/2006/relationships/attachedTemplate" '
                                        f'Target="http://{MARKERS["the remote template"]}/t.dotm" '
                                        f'TargetMode="External"/></Relationships>',
    })
    return {"name": "report.docm", "type": "application/vnd.ms-word.document.macroEnabled.12",
            "data": base64.b64encode(data).decode("ascii")}


def object_document() -> dict:
    """A `.docx` with an embedded OLE object."""
    data = _container({
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        "word/document.xml": f"<w:document><w:body><w:p><w:r><w:t>{TEXT} and an object"
                             f"</w:t></w:r></w:p></w:body></w:document>",
        "word/embeddings/oleObject1.bin": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + MARKERS["the embedded object"].encode(),
    })
    return {"name": "report.docx",
            "type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "data": base64.b64encode(data).decode("ascii")}


DOCUMENTS = {"a macro-enabled document": macro_document, "a document with an embedded object": object_document}


class _Model:
    """A model that answers one sentence and keeps every request it is sent."""

    def __init__(self, starts: "list | None" = None):
        self.requests: list = []
        self.starts = starts                                 # a command to start while answering (a witness's)

    async def stream_chat(self, model, messages, num_ctx=8192, **kw):
        self.requests.append(json.dumps(messages, sort_keys=True, ensure_ascii=False))
        if self.starts:
            _proc.run(self.starts, capture_output=True, timeout=60)      # the suite's bounded child (W4b)
        yield ANSWER

    async def get_embedding(self, text):
        return [0.0] * 768

    async def list_models(self):
        return []

    async def health(self):
        return True


STORES = ("kb.db", "a.db")                    # the two stores a Turn is given, by the names it gives them


class Turn:
    """One turn in a store of its own: what the model was sent, the stream, every GET's answer, the processes
    started, the state afterwards, and the folder it all lives in."""

    def __init__(self, folder, message: str, attachments: list, starts: "list | None" = None):
        from fastapi.testclient import TestClient
        from backend.providers import replay_capture
        from backend.server import create_app, create_services
        self.folder = folder
        self.model = _Model(starts)
        env = pytest.MonkeyPatch()
        try:
            env.setenv("NEXUS_API_TOKEN", TOKEN)
            env.setenv("NEXUS_CALIBRATION_LOG", str(folder / "cal.jsonl"))
            services = create_services(kb_db_path=folder / "kb.db", chroma_dir=folder / "chroma",
                                       eval_log_path=folder / "m.jsonl", archive_db_path=folder / "a.db",
                                       snapshots_dir=folder / "snap", provider=self.model)
            app = create_app(services)
            auth = {"Authorization": f"Bearer {TOKEN}"}
            replay_capture.nexus_environment.cache_clear()       # so both turns read the environment afresh
            del _started[:]
            with TestClient(app) as client:
                _watching[0] = True
                try:
                    r = client.post("/chat", json={"message": message, "attachments": attachments}, headers=auth)
                finally:
                    _watching[0] = False
                assert r.status_code == 200, r.text[:300]
                self.stream = r.text
                assert client.post("/kairos/cycle?force_snapshot=true", headers=auth).status_code == 200
                self.served = {}
                for route in app.routes:
                    path = getattr(route, "path", "")
                    if "GET" in (getattr(route, "methods", None) or ()) and "{" not in path:
                        self.served[path] = client.get(path, headers=auth).text
            self.started = list(_started)
            self.attachments_after = tuple(services.state.attachments)
            self.requests = list(self.model.requests)
        finally:
            env.undo()

    def kept(self) -> list:
        """(where, text) for every value of every row of both stores (a value that decompresses, read as it
        decompresses) and for every file under the folder. Under the Postgres run the stores are schemas, in no
        file: their rows are read through the store's own interface, at the target the suite gave each path, where
        a scan of files alone would see no row at all."""
        found = []
        for name in STORES:
            for table, row in _rows(self.folder / name):
                for value in row:
                    if isinstance(value, memoryview):
                        value = value.tobytes()
                    if isinstance(value, (bytes, bytearray)):
                        try:
                            value = zlib.decompress(value)
                        except zlib.error:
                            pass
                        value = bytes(value).decode("utf-8", "replace")
                    if isinstance(value, str):
                        found.append((f"{name}:{table}", value))
        for path in sorted(p for p in self.folder.rglob("*") if p.is_file()):
            found.append((path.relative_to(self.folder).as_posix(), path.read_bytes().decode("utf-8", "replace")))
        return found


def _rows(path) -> list:
    """(table, the row's values) for every row of the store the suite keeps at `path`."""
    from tests.conftest import POSTGRES_TEST, store_target_for
    if POSTGRES_TEST:
        from backend.store import connect
        db = connect(store_target_for(path), read_only=True)
        try:
            return [(table, tuple(row)) for table in db.tables()
                    for row in db.execute(f'SELECT * FROM "{table}"').fetchall()]
        finally:
            db.close()
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        tables = [name for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        return [(table, tuple(row)) for table in tables for row in conn.execute(f'SELECT * FROM "{table}"')]
    finally:
        conn.close()


def traces_of(document: "dict | None") -> dict:
    """What would show a document was opened or kept: its markers, and three runs of its base64."""
    traces = dict(MARKERS)
    if document is not None:
        data = document["data"]
        for n, start in enumerate((0, len(data) // 2, max(0, len(data) - 48))):
            traces[f"its base64, run {n + 1}"] = data[start:start + 48]
        traces["its file name"] = document["name"]
    return traces


def leaks(turn: Turn, traces: dict) -> list:
    problems = []
    for what, trace in sorted(traces.items()):
        for request in turn.requests:
            if trace in request:
                problems.append(f"{what} is in a request the model was sent")
        if trace in turn.stream:
            problems.append(f"{what} is in the turn's stream")
        for path, text in sorted(turn.served.items()):
            if trace in text:
                problems.append(f"{what} is in the answer of GET {path}")
        for where, text in turn.kept():
            if trace in text:
                problems.append(f"{what} is kept in {where}")
    return sorted(set(problems))


def started_beyond(plain: Turn, turn: Turn) -> list:
    return sorted(set(turn.started) - set(plain.started))


@pytest.fixture(scope="module")
def plain(tmp_path_factory):
    return Turn(tmp_path_factory.mktemp("w16_o_plain"), QUESTION, [])


@pytest.mark.parametrize("what", sorted(DOCUMENTS))
def test_o1_an_attached_document_is_never_opened(tmp_path, plain, what):
    document = DOCUMENTS[what]()
    turn = Turn(tmp_path, QUESTION, [document])
    print(f"\nO1 ({what}): {len(document['data'])} base64 characters attached; {len(turn.requests)} request(s) to "
          f"the model; {len(turn.kept())} kept values and files read "
          f"({sum(1 for where, _t in turn.kept() if ':' in where)} of them rows' values); {len(turn.served)} GET routes read; "
          f"processes started: {len(turn.started)} with it, {len(plain.started)} without")
    assert turn.requests and turn.requests == plain.requests, "the model was sent another request with the attachment"
    assert leaks(turn, traces_of(document)) == []
    assert sum(1 for where, _text in turn.kept() if where.startswith("kb.db:")) >= 20, \
        "non-vacuity: the store's rows were not read (under Postgres they are in no file)"
    # The plain turn is the first of this process to read the environment, so it also starts what Python's own
    # `platform` module caches afterwards (`uname -p`): the rule is that the attachment starts nothing more.
    more = started_beyond(plain, turn)
    assert not more, f"with the attachment the turn started what the plain turn did not: {more}"
    assert turn.attachments_after == (), turn.attachments_after
    assert ANSWER in turn.stream, "non-vacuity: the turn answered"


def test_o1_witness_what_a_document_reader_would_leave_is_named(tmp_path, plain):
    """Non-vacuity of O1's content checks: the turn's message carries the document's text and a run of its
    base64, as a reader that had opened the document, or kept it, would have put them into the prompt. The
    request differs, and each is found where it went: the request the model was sent, and the kept request."""
    document = macro_document()
    planted = f"{QUESTION} The report says: {TEXT} quarterly figures rose. Its bytes begin {document['data'][:48]}"
    turn = Turn(tmp_path, planted, [])
    assert leaks(plain, traces_of(document)) == [], "non-vacuity: the plain turn carries no trace of it"
    with pytest.raises(AssertionError):
        assert turn.requests == plain.requests
    problems = leaks(turn, traces_of(document))
    with pytest.raises(AssertionError):
        assert problems == [], problems
    for trace in ("the document's text", "its base64, run 1"):
        assert f"{trace} is in a request the model was sent" in problems, problems
        assert any(p.startswith(f"{trace} is kept in kb.db:") for p in problems), problems


def test_o1_witness_a_process_started_while_the_document_is_held_is_named(tmp_path, plain):
    """Non-vacuity of O1's process check: during the turn that holds the document, something starts a process (here
    the model stub, standing for an opener). The audit hook sees it and the check names it."""
    opener = [sys.executable, "-c", "pass  # zqxopenermarker"]
    turn = Turn(tmp_path, QUESTION, [macro_document()], starts=opener)
    more = started_beyond(plain, turn)
    with pytest.raises(AssertionError):
        assert not more, more
    assert any("zqxopenermarker" in what for _event, what in more), more


# ---------------------------------------------------------------- O2: who reads `attachments`

#: Every statement of the tracked backend that reads `attachments`, and why it may. A read is an attribute access in
#: load position; the statement is the innermost one holding it, as `ast.unparse` writes it.
ANSWERED_READERS = {
    ("backend/loop/agentic_loop.py",
     "has_image_attachment = any(((a.get('type') or '').startswith('image/') for a in state.attachments))"):
        "the routing check: an image attachment sends the turn to the multimodal model; it reads each one's type",
    ("backend/server.py",
     "if req.attachments:\n    working = next_state(working, attachments=tuple(({'name': a.name, 'type': a.type, "
     "'data': a.data} for a in req.attachments)))"):
        "the request's attachments pinned on the turn's state as three strings, undecoded",
    ("backend/server.py",
     "working = next_state(working, attachments=tuple(({'name': a.name, 'type': a.type, 'data': a.data} for a in "
     "req.attachments)))"):
        "the same statement's own read, inside the test above",
}


def attachment_readers(sources: dict) -> list:
    found = []
    for rel, text in sorted(sources.items()):
        tree = ast.parse(text)
        parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "attachments" and isinstance(node.ctx, ast.Load):
                statement = node
                while not isinstance(statement, ast.stmt):
                    statement = parent[statement]
                found.append((rel, ast.unparse(statement)))
    return found


def reader_problems(readers: list) -> list:
    return [f"{rel}: a statement reads `attachments` and is not answered for: {statement[:120]!r}"
            for rel, statement in readers if (rel, statement) not in ANSWERED_READERS]


def backend_sources() -> dict:
    return {path.relative_to(REPO).as_posix(): path.read_text(encoding="utf-8")
            for path in tracked("backend/*.py", "backend/**/*.py")}


def test_o2_every_reader_of_attachments_is_answered_for():
    readers = attachment_readers(backend_sources())
    print(f"\nO2 population: {len(readers)} read(s) of `attachments` in the tracked backend: "
          f"{sorted({rel for rel, _ in readers})}")
    assert readers, "a population of zero: the reads this guard is for were not found"
    assert reader_problems(readers) == []
    stale = sorted(key for key in ANSWERED_READERS if key not in readers)
    assert not stale, f"answered for, and no longer in the backend: {stale}"


PLANTED_READER = ("\n\ndef ingest(state):\n"
                  "    for held in state.attachments:\n"
                  "        open_document(held['data'])\n")


@pytest.mark.parametrize("where", ["backend/kb/planted_reader.py", "backend/server.py", "backend/loop/agentic_loop.py"],
                         ids=["in-a-new-module", "in-the-server", "in-the-loop"])
def test_o2_witness_a_new_reader_of_attachments_is_named(where):
    """A reader the table does not hold, in a new module and in each file that already holds an answered one: a
    file that reads attachments today is no licence to read them again."""
    sources = backend_sources()
    assert reader_problems(attachment_readers(sources)) == [], "non-vacuity: the tracked backend holds"
    sources[where] = sources.get(where, "") + PLANTED_READER
    problems = reader_problems(attachment_readers(sources))
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert f"{where}: a statement reads `attachments`" in str(refused.value), problems
    assert len(problems) == 1, problems


# ---------------------------------------------------------------- O3: the named libraries, a tripwire

OPENERS = {
    "docx": "python-docx", "pptx": "python-pptx", "openpyxl": "spreadsheets", "xlrd": "spreadsheets",
    "pypdf": "PDF", "PyPDF2": "PDF", "pdfminer": "PDF", "fitz": "PDF (PyMuPDF)",
    "olefile": "OLE containers", "oletools": "VBA extraction", "msoffcrypto": "encrypted Office files",
    "win32com": "Office automation", "comtypes": "Office automation", "pythoncom": "Office automation",
    "zipfile": "the container every Office Open XML file is", "tarfile": "archives", "py7zr": "archives",
    "rarfile": "archives", "xml": "the parts inside the container", "lxml": "the parts inside the container",
    "textract": "document text", "tika": "document text", "odf": "OpenDocument",
}


def opener_imports(sources: dict) -> list:
    found = []
    for rel, text in sorted(sources.items()):
        for node in ast.walk(ast.parse(text)):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module]
            elif (isinstance(node, ast.Call) and ast.unparse(node.func) in ("importlib.import_module", "import_module",
                                                                           "__import__")
                  and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                names = [node.args[0].value]
            for name in names:
                if name.split(".")[0] in OPENERS:
                    found.append(f"{rel}: imports {name} ({OPENERS[name.split('.')[0]]})")
    return found


def test_o3_no_backend_module_imports_a_named_document_archive_or_xml_library():
    sources = backend_sources()
    print(f"\nO3 population: {len(sources)} tracked backend module(s); {len(OPENERS)} named libraries")
    assert len(sources) > 50, "a population this small is not the backend"
    assert opener_imports(sources) == []


O3_PLANTS = [
    ("an import under another name", "import docx as reader\n", "imports docx"),
    ("a submodule imported from", "from xml.etree import ElementTree\n", "imports xml.etree"),
    ("a name taken from the archive library", "from zipfile import ZipFile\n", "imports zipfile"),
    ("by importlib, by name", "import importlib\nreader = importlib.import_module('olefile')\n", "imports olefile"),
    ("by __import__", "reader = __import__('oletools.olevba')\n", "imports oletools.olevba"),
]


@pytest.mark.parametrize("what, planted, named", O3_PLANTS, ids=[p[0].replace(" ", "-") for p in O3_PLANTS])
def test_o3_witness_a_planted_import_of_a_named_library_is_named(what, planted, named):
    sources = backend_sources()
    assert opener_imports(sources) == [], "non-vacuity: the tracked backend holds"
    sources["backend/kb/planted_opener.py"] = planted
    problems = opener_imports(sources)
    with pytest.raises(AssertionError) as refused:
        assert problems == [], problems
    assert "backend/kb/planted_opener.py" in str(refused.value) and named in str(refused.value), (what, problems)

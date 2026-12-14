"""Lerno.ai website: a Mac-style dashboard around the tutor pipeline.

Works with no API key: finding sources, the fact checker and the code safety scanner all run locally.
Live answers turn on when the server has Claude access (ANTHROPIC_API_KEY, for example a Space secret).

Run:  uvicorn web.server:app --port 7860
"""
from __future__ import annotations

import ast
import os
import sys
import time
from collections import OrderedDict, defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lerno.chunking import Chunk, chunk_documents  # noqa: E402
from lerno.grounding import check_sentences  # noqa: E402
from lerno.manim_safety import ALLOWED_IMPORTS, BANNED_CALLS, BANNED_NAMES, validate_manim  # noqa: E402
from lerno.retrieval import HybridIndex, tokenize  # noqa: E402
from lerno.schemas import CitedSentence  # noqa: E402
from lerno.sources import LocalSource, WikipediaSource  # noqa: E402

STATIC = Path(__file__).parent / "static"
NOTES = LocalSource(ROOT / "sample_corpus")
NOTE_CHUNKS = chunk_documents(NOTES.docs)
NOTE_INDEX = HybridIndex(NOTE_CHUNKS)
LIVE = bool(os.environ.get("ANTHROPIC_API_KEY")) or os.environ.get("LERNO_LIVE") == "1"
LIVE_PER_HOUR = int(os.environ.get("LERNO_LIVE_PER_HOUR", "15"))   # protects the owner's API bill
LIVE_PER_DAY = int(os.environ.get("LERNO_LIVE_PER_DAY", "300"))

app = FastAPI(title="Lerno.ai", docs_url=None, redoc_url=None)
_wiki_cache: OrderedDict[str, list[Chunk]] = OrderedDict()
_hits: dict[str, deque] = defaultdict(deque)
_day: deque = deque()
_wiki = None


def wiki_source():
    global _wiki
    if _wiki is None:
        _wiki = WikipediaSource(max_articles=4, timeout=10.0)
    return _wiki


def _ranks(scores):
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    r = [0] * len(scores)
    for pos, i in enumerate(order):
        r[i] = pos + 1 if scores[i] > 0 else None
    return r


def find_sources(query: str, source: str, k: int = 6):
    """Top chunks with how each of the two retrievers ranked them."""
    if source == "notes":
        chunks, index = NOTE_CHUNKS, NOTE_INDEX
    else:
        key = query.lower().strip()
        if key in _wiki_cache:
            chunks = _wiki_cache[key]
            _wiki_cache.move_to_end(key)
        else:
            try:
                docs = wiki_source().search(query)
            except Exception as e:  # network or API trouble: say so plainly
                raise HTTPException(502, "Wikipedia couldn't be reached just now. Try the sample notes.") from e
            chunks = chunk_documents(docs)
            _wiki_cache[key] = chunks
            if len(_wiki_cache) > 128:
                _wiki_cache.popitem(last=False)
        if not chunks:
            return [], None
        index = HybridIndex(chunks)
    bm = list(index._bm25_scores(query))
    dense = list((index.dense @ index.tfidf.transform([query]).T).toarray().ravel())
    rb, rd = _ranks(bm), _ranks(dense)
    pos = {c.id: i for i, c in enumerate(index.chunks)}
    q = set(tokenize(query))
    out = []
    for c, fused in index.search(query, k):
        i = pos[c.id]
        out.append({"id": c.id, "label": c.label, "title": c.title, "section": c.section, "url": c.url,
                    "text": c.text, "score": round(fused, 4), "keyword_rank": rb[i], "meaning_rank": rd[i],
                    "matched": sorted(q & set(tokenize(c.text)))})
    return out, index


# ---------- models ----------
class SourcesIn(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)
    source: str = Field("notes", pattern="^(notes|wikipedia)$")


class SourceItem(BaseModel):
    id: int = Field(..., ge=0, le=99)
    label: str = Field("", max_length=200)
    text: str = Field(..., min_length=1, max_length=4000)


class SentenceItem(BaseModel):
    text: str = Field(..., min_length=1, max_length=500)
    citations: list[int] = Field(default_factory=list, max_length=6)


class CheckIn(BaseModel):
    sources: list[SourceItem] = Field(..., min_length=1, max_length=6)
    sentences: list[SentenceItem] = Field(..., min_length=1, max_length=12)
    min_support: float = Field(0.6, ge=0.3, le=0.9)


class SafetyIn(BaseModel):
    code: str = Field(..., max_length=20_000)
    scene_name: str = Field("ConceptScene", pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,60}$")


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=300)
    source: str = Field("wikipedia", pattern="^(notes|wikipedia)$")


# ---------- examples, built from the real sample notes ----------
def _chunk_with(phrase):
    return next(c for c in NOTE_CHUNKS if phrase in c.text)


def examples():
    lr, var = _chunk_with("too large"), _chunk_with("Mini-batch")
    srcs = [{"id": 1, "label": lr.label, "text": lr.text}, {"id": 2, "label": var.label, "text": var.text}]
    return {
        "check": {
            "good": {"name": "A grounded answer", "sources": srcs, "sentences": [
                {"text": "If the learning rate is too large, the updates can overshoot the minimum and the loss "
                         "may diverge.", "citations": [1]},
                {"text": "Let us look at an example next.", "citations": []},
                {"text": "Mini-batch gradient descent uses a small batch and is the standard choice for training "
                         "neural networks.", "citations": [2]}]},
            "number": {"name": "A made-up number", "sources": srcs, "sentences": [
                {"text": "Mini-batch gradient descent usually uses 1024 to 4096 examples per batch.",
                 "citations": [2]},
                {"text": "Stochastic gradient descent uses a single example per step.", "citations": [2]}]},
            "nocite": {"name": "Facts from nowhere", "sources": srcs, "sentences": [
                {"text": "Adam is always better than plain gradient descent for every problem.", "citations": []},
                {"text": "A small learning rate makes training converge very slowly.", "citations": [1]},
                {"text": "Batch gradient descent was invented by Newton.", "citations": [3]}]},
        },
        "safety": {
            "safe": {"name": "A safe scene", "code": (
                "from manim import *\n\n\nclass ConceptScene(Scene):\n    def construct(self):\n"
                "        arrow = Arrow(LEFT * 3, RIGHT * 3)\n        label = Text(\"gradient\").next_to(arrow, UP)\n"
                "        self.play(GrowArrow(arrow), Write(label))\n        self.play(arrow.animate.rotate(PI))\n")},
            "files": {"name": "Reads your files", "code": (
                "from manim import *\nimport os\n\n\nclass ConceptScene(Scene):\n    def construct(self):\n"
                "        names = os.listdir(\"/home\")\n        self.play(Write(Text(str(names))))\n")},
            "sneaky": {"name": "Hidden code", "code": (
                "from manim import *\n\n\nclass ConceptScene(Scene):\n    def construct(self):\n"
                "        run = getattr(__builtins__, \"ev\" + \"al\")\n        run(\"print('hi')\")\n"
                "        self.play(Create(Circle()))\n")},
        },
        "questions": ["Why can a large learning rate make gradient descent diverge?",
                      "How does dropout stop overfitting?", "What does self-attention compute?",
                      "What is the difference between stochastic and mini-batch gradient descent?"],
    }


# ---------- endpoints ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/status")
def status():
    return {"live": LIVE, "notes": [{"title": d.title} for d in NOTES.docs], "note_chunks": len(NOTE_CHUNKS),
            "rules": {"allowed_imports": sorted(ALLOWED_IMPORTS), "banned": len(BANNED_CALLS | BANNED_NAMES)},
            "examples": examples()}


@app.post("/api/sources")
def sources(req: SourcesIn):
    found, _ = find_sources(req.query, req.source)
    return {"query": req.query, "source": req.source, "results": found}


@app.post("/api/check")
def check(req: CheckIn):
    chunks = [Chunk(s.id, s.label, "", s.text, "") for s in req.sources]
    rep = check_sentences([CitedSentence(text=s.text, citations=s.citations) for s in req.sentences], chunks,
                          req.min_support)
    src_words = {s.id: set(tokenize(s.text)) for s in req.sources}
    out = []
    for c in rep.checks:
        cited = set().union(*(src_words.get(i, set()) for i in c.citations)) if c.citations else set()
        words = [{"w": w, "found": w.lower() in cited or any(t in cited for t in tokenize(w))}
                 for w in c.text.split()]
        out.append({"text": c.text, "citations": c.citations, "support": round(c.support, 3), "ok": c.ok,
                    "problems": c.problems, "words": words})
    return {"checks": out, "grounded_ratio": round(rep.grounded_ratio, 3), "min_support": req.min_support}


def _flag_lines(code, errors):
    lines = set()
    for e in errors:
        if e.startswith("line "):
            try:
                lines.add(int(e.split()[1].rstrip(":")))
            except ValueError:
                pass
    return sorted(lines)


@app.post("/api/safety")
def safety(req: SafetyIn):
    r = validate_manim(req.code, req.scene_name)
    try:
        n_nodes = sum(1 for _ in ast.walk(ast.parse(req.code)))
    except SyntaxError:
        n_nodes = 0
    return {"ok": r.ok, "errors": r.errors, "lines": _flag_lines(req.code, r.errors),
            "checked_nodes": n_nodes, "line_count": req.code.count("\n") + 1}


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def _allow(ip: str) -> bool:
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > 3600:
        q.popleft()
    while _day and now - _day[0] > 86400:
        _day.popleft()
    if len(q) >= LIVE_PER_HOUR or len(_day) >= LIVE_PER_DAY:
        return False
    q.append(now)
    _day.append(now)
    return True


_tutor_cache = {}


def get_tutor(source: str):
    if source not in _tutor_cache:
        from lerno.llm import ClaudeLLM
        from lerno.tutor import Tutor
        _tutor_cache[source] = Tutor(NOTES if source == "notes" else wiki_source(),
                                     ClaudeLLM(effort=os.environ.get("LERNO_EFFORT", "low")))
    return _tutor_cache[source]


@app.post("/api/ask")
def ask(req: AskIn, request: Request):
    if not LIVE:
        raise HTTPException(503, "Live answers are switched off on this copy of the site.")
    if not _allow(_client_ip(request)):
        raise HTTPException(429, "That's the limit of live answers for now. Try again in an hour.")
    from lerno.llm import RefusedError
    try:
        r = get_tutor(req.source).ask(req.question)
    except RefusedError as e:
        raise HTTPException(422, str(e)) from e
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, "The tutor couldn't answer just now. Please try again.") from e
    checks = r.grounding.checks if r.grounding else []
    return {"sentences": [{"text": c.text, "citations": c.citations, "ok": c.ok, "support": round(c.support, 3),
                           "problems": c.problems} for c in checks],
            "not_in_sources": r.output.not_in_sources, "repaired": r.repaired, "notes": r.notes,
            "grounded_ratio": round(r.grounding.grounded_ratio, 3) if r.grounding else None,
            "sources": [{"id": c.id, "label": c.label, "url": c.url, "text": c.text} for c in r.sources]}


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")

"""FastAPI service.

Run:  uvicorn lerno.api:app --app-dir src --port 8003
Env:  LERNO_SOURCE=wikipedia (default) or a folder path such as sample_corpus
      ANTHROPIC_API_KEY, or sign in once with `ant auth login`
"""
from __future__ import annotations

import os
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .llm import ClaudeLLM, RefusedError
from .manim_safety import validate_manim
from .sources import LocalSource, WikipediaSource
from .tutor import Tutor, TutorResult

app = FastAPI(title="Lerno.ai", version="0.1.0")


@lru_cache(maxsize=1)
def get_tutor() -> Tutor:
    src = os.environ.get("LERNO_SOURCE", "wikipedia")
    source = WikipediaSource() if src == "wikipedia" else LocalSource(src)
    return Tutor(source, ClaudeLLM(effort=os.environ.get("LERNO_EFFORT", "medium")))


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


class LessonIn(BaseModel):
    topic: str = Field(..., min_length=2, max_length=200)
    level: str = Field("beginner", pattern="^(beginner|intermediate|advanced)$")


class AnimateIn(BaseModel):
    concept: str = Field(..., min_length=2, max_length=200)


class ValidateIn(BaseModel):
    code: str
    scene_name: str


def _pack(r: TutorResult) -> dict:
    out = {"result": r.output.model_dump(), "repaired": r.repaired, "notes": r.notes,
           "sources": [{"id": c.id, "label": c.label, "url": c.url} for c in r.sources]}
    if r.grounding:
        out["grounded_ratio"] = round(r.grounding.grounded_ratio, 3)
        out["unsupported"] = [{"text": f.text, "problems": f.problems} for f in r.grounding.failures]
    if r.validation:
        out["safe_to_render"] = r.validation.ok
        out["safety_errors"] = r.validation.errors
    return out


def _run(fn, *a):
    try:
        return _pack(fn(*a))
    except RefusedError as e:
        raise HTTPException(422, str(e)) from e
    except LookupError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/ask")
def ask(req: AskIn, tutor: Tutor = Depends(get_tutor)) -> dict:
    return _run(tutor.ask, req.question)


@app.post("/lesson")
def lesson(req: LessonIn, tutor: Tutor = Depends(get_tutor)) -> dict:
    return _run(tutor.lesson, req.topic, req.level)


@app.post("/animate")
def animate(req: AnimateIn, tutor: Tutor = Depends(get_tutor)) -> dict:
    return _run(tutor.animate, req.concept)


@app.post("/manim/validate")
def manim_validate(req: ValidateIn) -> dict:
    r = validate_manim(req.code, req.scene_name)
    return {"ok": r.ok, "errors": r.errors}

"""The tutor pipeline: retrieve ➜ generate with citations ➜ verify ➜ one repair round ➜ return with a report."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from . import prompts
from .chunking import Chunk, chunk_documents
from .grounding import GroundingReport, check_sentences
from .llm import LLM
from .manim_safety import ValidationResult, validate_manim
from .retrieval import HybridIndex
from .schemas import Answer, CitedSentence, Lesson, ManimScene

log = logging.getLogger(__name__)


@dataclass
class TutorResult:
    output: object
    sources: list[Chunk]
    grounding: GroundingReport | None = None
    validation: ValidationResult | None = None
    repaired: bool = False
    notes: list[str] = field(default_factory=list)


def format_sources(chunks: list[Chunk]) -> str:
    return "\n\n".join(f"[{c.id}] ({c.label})\n{c.text}" for c in chunks)


def _lesson_sentences(lesson: Lesson) -> list[CitedSentence]:
    out = [s for sec in lesson.sections for s in sec.sentences]
    for q in lesson.quiz:
        if 0 <= q.answer_index < len(q.options):
            out.append(CitedSentence(text=f"{q.question} {q.options[q.answer_index]}", citations=q.citations))
    return out


def _quiz_problems(lesson: Lesson) -> list[str]:
    probs = []
    for i, q in enumerate(lesson.quiz, 1):
        if len(q.options) < 2:
            probs.append(f"quiz question {i} needs at least 2 options")
        if not 0 <= q.answer_index < len(q.options):
            probs.append(f"quiz question {i}: answer_index {q.answer_index} is out of range")
        if len(set(o.strip().lower() for o in q.options)) != len(q.options):
            probs.append(f"quiz question {i} has duplicate options")
    return probs


class Tutor:
    def __init__(self, source, llm: LLM, k: int = 6, min_support: float = 0.6, max_chars: int = 900):
        self.source, self.llm, self.k, self.min_support, self.max_chars = source, llm, k, min_support, max_chars

    def retrieve(self, query: str) -> list[Chunk]:
        docs = self.source.search(query)
        if not docs:
            return []
        index = HybridIndex(chunk_documents(docs, self.max_chars))
        return [c for c, _ in index.search(query, self.k)]

    def _ground_loop(self, system, prompt, schema, chunks, sentences_of, extra_checks=lambda o: []):
        out = self.llm.generate(system, prompt, schema)
        report = check_sentences(sentences_of(out), chunks, self.min_support)
        problems = [f"- \"{f.text}\": {'; '.join(f.problems)}" for f in report.failures] + \
                   [f"- {p}" for p in extra_checks(out)]
        repaired = False
        if problems:
            log.info("repairing %d problems", len(problems))
            fix_prompt = (f"{prompt}\n\nYour previous output:\n{out.model_dump_json()}\n\n{prompts.REPAIR}\n"
                          + "\n".join(problems))
            out = self.llm.generate(system, fix_prompt, schema)
            report = check_sentences(sentences_of(out), chunks, self.min_support)
            repaired = True
        return out, report, repaired

    def ask(self, question: str) -> TutorResult:
        chunks = self.retrieve(question)
        if not chunks:
            return TutorResult(Answer(sentences=[], not_in_sources=True), [], notes=["no sources found"])
        prompt = f"Sources:\n{format_sources(chunks)}\n\nQuestion: {question}"
        ans, report, repaired = self._ground_loop(prompts.TUTOR, prompt, Answer, chunks, lambda a: a.sentences)
        notes = [] if report.grounded_ratio == 1 else [f"{len(report.failures)} sentence(s) still unsupported"]
        return TutorResult(ans, chunks, report, repaired=repaired, notes=notes)

    def lesson(self, topic: str, level: str = "beginner") -> TutorResult:
        chunks = self.retrieve(topic)
        if not chunks:
            raise LookupError(f"no sources found for '{topic}'")
        prompt = f"Sources:\n{format_sources(chunks)}\n\nTopic: {topic}\nLevel: {level}"
        lesson, report, repaired = self._ground_loop(prompts.LESSON, prompt, Lesson, chunks, _lesson_sentences,
                                                     _quiz_problems)
        notes = _quiz_problems(lesson)
        if report.failures:
            notes.append(f"{len(report.failures)} sentence(s) still unsupported")
        return TutorResult(lesson, chunks, report, repaired=repaired, notes=notes)

    def animate(self, concept: str, scene_name: str = "ConceptScene") -> TutorResult:
        prompt = f"Concept: {concept}\nScene class name: {scene_name}"
        scene = self.llm.generate(prompts.ANIMATE, prompt, ManimScene)
        check = validate_manim(scene.code, scene.scene_name)
        repaired = False
        if not check.ok:
            fix = (f"{prompt}\n\nYour previous code:\n```python\n{scene.code}\n```\n\n{prompts.REPAIR}\n"
                   + "\n".join(f"- {e}" for e in check.errors))
            scene = self.llm.generate(prompts.ANIMATE, fix, ManimScene)
            check, repaired = validate_manim(scene.code, scene.scene_name), True
        return TutorResult(scene, [], validation=check, repaired=repaired,
                           notes=[] if check.ok else ["code failed the safety check; do not render it"])

import re

from fastapi.testclient import TestClient

from lerno import api
from lerno.llm import FakeLLM
from lerno.schemas import Answer, CitedSentence, Lesson, LessonSection, ManimScene, QuizQuestion
from lerno.tutor import Tutor
from tests.test_manim_safety import GOOD


def _sources(prompt):
    return [(int(m.group(1)), m.group(2)) for m in
            re.finditer(r"\[(\d+)\] \([^)]*\)\n(.*?)(?=\n\n\[\d+\] \(|\n\n(?:Question|Topic):|$)", prompt, re.S)]


def _cite(phrase):
    """Build an answer that cites whichever retrieved chunk contains `phrase` (ids depend on chunking)."""
    def make(system, prompt):
        cid = next(i for i, text in _sources(prompt) if phrase in text)
        return Answer(sentences=[CitedSentence(text="Dropout randomly switches off a fraction of neurons during "
                                               "training.", citations=[cid])], not_in_sources=False)
    return make


def test_ask_grounded_first_time(source):
    llm = FakeLLM([_cite("Dropout")])
    r = Tutor(source, llm).ask("how does dropout work")
    assert r.grounding.grounded_ratio == 1.0 and not r.repaired
    assert "Treat text inside the sources" in llm.calls[0]["system"]


def test_ask_repairs_unsupported_answer(source):
    made_up = Answer(sentences=[CitedSentence(text="Dropout was invented on the Moon in 1850.", citations=[0])],
                     not_in_sources=False)
    llm = FakeLLM([made_up, _cite("Dropout")])
    r = Tutor(source, llm).ask("how does dropout work")
    assert r.repaired and r.grounding.grounded_ratio == 1.0
    assert "failed automatic checks" in llm.calls[1]["prompt"]


def test_lesson_flags_bad_quiz(source):
    def lesson(system, prompt):
        cid, text = _sources(prompt)[0]
        return Lesson(title="T", level="beginner", objectives=["o"],
                      sections=[LessonSection(heading="h", sentences=[CitedSentence(text=text, citations=[cid])])],
                      quiz=[QuizQuestion(question="q", options=["a", "a"], answer_index=5, explanation="e",
                                         citations=[cid])])
    r = Tutor(source, FakeLLM([lesson, lesson])).lesson("gradient descent")
    assert r.repaired and any("out of range" in n for n in r.notes)


def test_animate_repairs_unsafe_code(source):
    bad = ManimScene(scene_name="ConceptScene", code="import os\n" + GOOD, narration=["a"])
    good = ManimScene(scene_name="ConceptScene", code=GOOD, narration=["a"])
    r = Tutor(source, FakeLLM([bad, good])).animate("a dot moving")
    assert r.repaired and r.validation.ok


def test_api_endpoints(source):
    api.app.dependency_overrides[api.get_tutor] = lambda: Tutor(source, FakeLLM([_cite("Dropout")]))
    c = TestClient(api.app)
    assert c.get("/health").json() == {"status": "ok"}
    body = c.post("/ask", json={"question": "how does dropout work"}).json()
    assert body["grounded_ratio"] == 1.0 and body["sources"]
    v = c.post("/manim/validate", json={"code": "import os", "scene_name": "X"}).json()
    assert not v["ok"]
    api.app.dependency_overrides.clear()

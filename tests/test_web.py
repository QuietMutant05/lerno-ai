"""The website's endpoints, offline: no API key and no network needed."""
import re
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web import server  # noqa: E402

from lerno.llm import FakeLLM  # noqa: E402
from lerno.schemas import Answer, CitedSentence  # noqa: E402
from lerno.tutor import Tutor  # noqa: E402

c = TestClient(server.app)


def test_page_and_sources_from_notes():
    assert "Lerno.ai" in c.get("/").text
    r = c.post("/api/sources", json={"query": "how does dropout stop overfitting", "source": "notes"}).json()
    top = r["results"][0]
    assert top["label"] == "Overfitting › Remedies" and "dropout" in top["matched"]
    assert top["keyword_rank"] == 1


def test_fact_checker_examples_behave_as_labelled():
    ex = c.get("/api/status").json()["examples"]["check"]
    res = {k: c.post("/api/check", json={"sources": v["sources"], "sentences": v["sentences"]}).json()
           for k, v in ex.items()}
    assert res["good"]["grounded_ratio"] == 1.0
    assert "numbers not found" in res["number"]["checks"][0]["problems"][0]
    assert [x["ok"] for x in res["nocite"]["checks"]] == [False, True, False]


def test_safety_scanner_flags_the_right_lines():
    ex = c.get("/api/status").json()["examples"]["safety"]
    assert c.post("/api/safety", json={"code": ex["safe"]["code"]}).json()["ok"]
    bad = c.post("/api/safety", json={"code": ex["files"]["code"]}).json()
    assert not bad["ok"] and bad["lines"] == [2, 7]


def test_live_answers_off_without_key_and_rate_limited_when_on(monkeypatch):
    assert c.post("/api/ask", json={"question": "what is dropout"}).status_code == 503
    answer = Answer(sentences=[CitedSentence(text="Dropout randomly switches off a fraction of neurons during "
                                                  "training.", citations=[])], not_in_sources=False)

    def fake(system, prompt):
        hit = int(re.search(r"\[(\d+)\] \(Overfitting › Remedies\)", prompt).group(1))
        return Answer(sentences=[CitedSentence(text=answer.sentences[0].text, citations=[hit])], not_in_sources=False)

    monkeypatch.setattr(server, "LIVE", True)
    monkeypatch.setattr(server, "LIVE_PER_HOUR", 2)
    monkeypatch.setattr(server, "get_tutor", lambda src: Tutor(server.NOTES, FakeLLM([fake] * 5)))
    r = c.post("/api/ask", json={"question": "how does dropout work", "source": "notes"})
    assert r.status_code == 200 and r.json()["grounded_ratio"] == 1.0
    assert c.post("/api/ask", json={"question": "how does dropout work", "source": "notes"}).status_code == 200
    assert c.post("/api/ask", json={"question": "how does dropout work", "source": "notes"}).status_code == 429

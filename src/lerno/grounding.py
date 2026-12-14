"""Check that every sentence the model wrote is backed by the source chunks it cites.

Two checks per sentence:
  1. citation validity: every cited id must be one of the chunks we actually gave the model;
  2. lexical support: the share of the sentence's content words (and numbers) that appear in the cited text.
A sentence fails if it cites nothing, cites an id we never gave, or its support is below the threshold.
Numbers are checked strictly: a number in the sentence that is absent from the cited text always fails.
This is deliberately simple and transparent; it catches made-up facts and wrong citations, not paraphrase errors.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .chunking import Chunk
from .retrieval import tokenize
from .schemas import CitedSentence

_NUM = re.compile(r"\b\d[\d,.]*\b")
# Words that carry no factual claim on their own ("Let us look at an example.", "Now, the next step.").
CONNECTIVES = frozenset("let us see look now next first then so here example examples step steps closer more "
                        "detail details summary summarise summarize recap together start begin note".split())


def _stem(t: str) -> str:
    for suf in ("ies", "es", "s", "ing", "ed"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


@dataclass
class SentenceCheck:
    text: str
    citations: list[int]
    support: float
    ok: bool
    problems: list[str] = field(default_factory=list)


@dataclass
class GroundingReport:
    checks: list[SentenceCheck]

    @property
    def grounded_ratio(self) -> float:
        return sum(c.ok for c in self.checks) / len(self.checks) if self.checks else 1.0

    @property
    def failures(self) -> list[SentenceCheck]:
        return [c for c in self.checks if not c.ok]


def check_sentences(sentences: list[CitedSentence], chunks: list[Chunk], min_support: float = 0.6) -> GroundingReport:
    by_id = {c.id: c for c in chunks}
    out = []
    for s in sentences:
        words = {_stem(t) for t in tokenize(s.text) if not t.isdigit() and t not in CONNECTIVES}
        problems = []
        unknown = [i for i in s.citations if i not in by_id]
        if unknown:
            problems.append(f"cites sources that were not provided: {unknown}")
        cited = " ".join(by_id[i].text for i in s.citations if i in by_id)
        if not words and not _NUM.search(s.text):  # no content words: nothing factual to check
            out.append(SentenceCheck(s.text, s.citations, 1.0, not problems, problems))
            continue
        if not s.citations:
            problems.append("states content but cites no source")
        src_words = {_stem(t) for t in tokenize(cited)}
        # A sentence that is only a number has no content words: the number check below judges it.
        support = len(words & src_words) / len(words) if words else 1.0
        if s.citations and support < min_support:
            problems.append(f"low support in cited text ({support:.0%} of content words found)")
        missing_nums = [n for n in _NUM.findall(s.text) if n.rstrip(".,") not in cited]
        if missing_nums:
            problems.append(f"numbers not found in cited text: {missing_nums}")
        out.append(SentenceCheck(s.text, s.citations, support, not problems, problems))
    return GroundingReport(out)

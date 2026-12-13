"""Split documents into overlapping, sentence-aligned chunks that keep their section heading."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .sources import Document

_HEADING = re.compile(r"^(#{1,6}\s+|={2,}\s*)(.+?)(\s*={2,})?\s*$")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


@dataclass(frozen=True)
class Chunk:
    id: int
    title: str
    section: str
    text: str
    url: str

    @property
    def label(self) -> str:
        return f"{self.title} › {self.section}" if self.section else self.title


def _sections(text: str):
    section, buf = "", []
    for line in text.splitlines():
        m = _HEADING.match(line.strip())
        if m:
            if buf:
                yield section, " ".join(buf)
            section, buf = m.group(2).strip(), []
        elif line.strip():
            buf.append(line.strip())
    if buf:
        yield section, " ".join(buf)


def chunk_documents(docs: list[Document], max_chars: int = 900, overlap_sents: int = 1) -> list[Chunk]:
    chunks: list[Chunk] = []
    for doc in docs:
        for section, body in _sections(doc.text):
            sents = [s for s in _SENT.split(body) if s.strip()]
            cur: list[str] = []
            for s in sents:
                if cur and sum(len(x) + 1 for x in cur) + len(s) > max_chars:
                    chunks.append(Chunk(len(chunks), doc.title, section, " ".join(cur), doc.url))
                    cur = cur[-overlap_sents:] if overlap_sents else []
                cur.append(s)
            if cur:
                chunks.append(Chunk(len(chunks), doc.title, section, " ".join(cur), doc.url))
    return chunks

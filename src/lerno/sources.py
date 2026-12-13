"""Where knowledge comes from: Wikipedia (live) or a local folder of .md/.txt files (offline, tests)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx

WIKI_API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "lerno-ai/0.1 (educational project)"


@dataclass(frozen=True)
class Document:
    title: str
    text: str
    url: str


class WikipediaSource:
    """Search Wikipedia and fetch plain-text article extracts through the public MediaWiki API."""

    def __init__(self, max_articles: int = 4, timeout: float = 15.0, client: httpx.Client | None = None):
        self.max_articles = max_articles
        self.client = client or httpx.Client(timeout=timeout, headers={"User-Agent": USER_AGENT})

    def search(self, query: str) -> list[Document]:
        r = self.client.get(WIKI_API, params={"action": "query", "list": "search", "srsearch": query,
                                              "srlimit": self.max_articles, "format": "json"})
        r.raise_for_status()
        titles = [hit["title"] for hit in r.json()["query"]["search"]]
        return [d for d in (self.fetch(t) for t in titles) if d.text]

    def fetch(self, title: str) -> Document:
        r = self.client.get(WIKI_API, params={"action": "query", "prop": "extracts", "explaintext": 1,
                                              "titles": title, "redirects": 1, "format": "json"})
        r.raise_for_status()
        page = next(iter(r.json()["query"]["pages"].values()))
        slug = page.get("title", title).replace(" ", "_")
        return Document(title=page.get("title", title), text=page.get("extract", "") or "",
                        url=f"https://en.wikipedia.org/wiki/{slug}")


class LocalSource:
    """Every .md / .txt file in a folder is one document; the first '# ' line is its title."""

    def __init__(self, folder: str | Path):
        self.docs = []
        for p in sorted(Path(folder).glob("*")):
            if p.suffix.lower() not in {".md", ".txt"}:
                continue
            text = p.read_text(encoding="utf-8")
            first = text.splitlines()[0] if text else p.stem
            title = first[2:].strip() if first.startswith("# ") else p.stem.replace("_", " ")
            self.docs.append(Document(title=title, text=text, url=f"file://{p.name}"))

    def search(self, query: str) -> list[Document]:
        return list(self.docs)

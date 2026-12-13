"""Hybrid retrieval over chunks: BM25 (exact terms) + TF-IDF cosine (soft match), fused with reciprocal rank."""
from __future__ import annotations

import re

import numpy as np
from scipy import sparse
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer

from .chunking import Chunk

_TOKEN = re.compile(r"[a-z0-9]+")
STOP = frozenset("a an and are as at be by for from how in is it of on or that the this to was what when where which "
                 "who why with does do can you explain".split())


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOP]


class HybridIndex:
    def __init__(self, chunks: list[Chunk], k1: float = 1.2, b: float = 0.75, rrf_k: int = 60):
        if not chunks:
            raise ValueError("no chunks to index")
        self.chunks, self.k1, self.b, self.rrf_k = chunks, k1, b, rrf_k
        docs = [f"{c.title} {c.section} {c.text}" for c in chunks]
        self.cv = CountVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None)
        tf = self.cv.fit_transform(docs).tocsc().astype(np.float32)
        n = tf.shape[0]
        df = np.diff(tf.indptr)
        self.idf = np.log(1 + (n - df + 0.5) / (df + 0.5)).astype(np.float32)
        dl = np.asarray(tf.sum(axis=1)).ravel()
        norm = self.k1 * (1 - self.b + self.b * dl / max(dl.mean(), 1e-9))
        tf = tf.tocoo()
        w = tf.data * (self.k1 + 1) / (tf.data + norm[tf.row])
        self.bm25 = sparse.csr_matrix((w, (tf.row, tf.col)), shape=tf.shape)
        self.tfidf = TfidfVectorizer(tokenizer=tokenize, lowercase=False, token_pattern=None, ngram_range=(1, 2),
                                     sublinear_tf=True)
        self.dense = self.tfidf.fit_transform(docs)

    def _bm25_scores(self, query: str) -> np.ndarray:
        q = self.cv.transform([query])
        q.data[:] = 1.0
        q = q.multiply(self.idf).tocsr()
        return np.asarray((self.bm25 @ q.T).todense()).ravel()

    def search(self, query: str, k: int = 6) -> list[tuple[Chunk, float]]:
        s1 = self._bm25_scores(query)
        s2 = (self.dense @ self.tfidf.transform([query]).T).toarray().ravel()
        fused = np.zeros(len(self.chunks))
        for s in (s1, s2):
            order = np.argsort(-s, kind="stable")
            ranks = np.empty_like(order)
            ranks[order] = np.arange(len(order))
            fused += np.where(s > 0, 1.0 / (self.rrf_k + ranks + 1), 0.0)
        top = np.argsort(-fused, kind="stable")[:k]
        return [(self.chunks[i], float(fused[i])) for i in top if fused[i] > 0]

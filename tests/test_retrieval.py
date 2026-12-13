from lerno.chunking import chunk_documents
from lerno.retrieval import HybridIndex
from lerno.sources import Document


def test_chunks_keep_sections_and_respect_size(source):
    chunks = chunk_documents(source.docs, max_chars=200)
    assert {c.section for c in chunks} >= {"Learning rate", "Self-attention", "Remedies"}
    assert all(len(c.text) <= 400 for c in chunks)
    assert [c.id for c in chunks] == list(range(len(chunks)))


def test_wikipedia_style_headings():
    doc = Document("X", "Intro text here.\n\n== History ==\nIt began in 1900.", "u")
    assert [c.section for c in chunk_documents([doc])] == ["", "History"]


def test_hybrid_search_finds_the_right_document(source):
    idx = HybridIndex(chunk_documents(source.docs, max_chars=300))
    cases = {"what happens if the learning rate is too large": "Gradient descent",
             "how does dropout prevent overfitting": "Overfitting",
             "query key value softmax": "Attention in transformers"}
    for q, title in cases.items():
        assert idx.search(q, k=1)[0][0].title == title, q

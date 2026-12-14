from lerno.chunking import Chunk
from lerno.grounding import check_sentences
from lerno.schemas import CitedSentence

CHUNKS = [Chunk(0, "Gradient descent", "Variants", "Mini-batch gradient descent uses a small batch, often 32 to 512 "
                "examples, and is the standard choice for training neural networks.", "u")]


def test_supported_sentence_passes():
    s = CitedSentence(text="Mini-batch gradient descent is the standard choice for training neural networks.",
                      citations=[0])
    assert check_sentences([s], CHUNKS).grounded_ratio == 1.0


def test_flags_unknown_citation_missing_citation_wrong_number_and_made_up_claim():
    bad = [
        CitedSentence(text="Mini-batch gradient descent is standard.", citations=[7]),
        CitedSentence(text="Mini-batch gradient descent is standard.", citations=[]),
        CitedSentence(text="Batches usually hold 64 to 1024 examples.", citations=[0]),
        CitedSentence(text="Quantum annealers replaced backpropagation entirely.", citations=[0]),
    ]
    report = check_sentences(bad, CHUNKS)
    assert report.grounded_ratio == 0.0
    probs = [" ".join(c.problems) for c in report.checks]
    assert "not provided" in probs[0] and "cites no source" in probs[1]
    assert "numbers not found" in probs[2] and "low support" in probs[3]


def test_transition_sentence_without_facts_needs_no_citation():
    assert check_sentences([CitedSentence(text="Let us see how.", citations=[])], CHUNKS).grounded_ratio == 1.0


def test_sentence_with_only_a_number_is_checked_not_crashed():
    found = CitedSentence(text="Often 512.", citations=[0])
    missing = CitedSentence(text="Which 1024", citations=[0])
    rep = check_sentences([found, missing], CHUNKS)
    assert rep.checks[0].ok
    assert not rep.checks[1].ok and any("1024" in p for p in rep.checks[1].problems)

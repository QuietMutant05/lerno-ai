"""Command-line demo:  python scripts/ask.py "your question"  [--local sample_corpus] [--lesson] [--animate]"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lerno.api import _pack  # noqa: E402
from lerno.llm import ClaudeLLM  # noqa: E402
from lerno.sources import LocalSource, WikipediaSource  # noqa: E402
from lerno.tutor import Tutor  # noqa: E402

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("text")
    p.add_argument("--local", help="answer from a folder of .md/.txt files instead of Wikipedia")
    p.add_argument("--lesson", action="store_true", help="build a lesson with a quiz instead of answering")
    p.add_argument("--animate", action="store_true", help="write a Manim scene for the concept")
    p.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    a = p.parse_args()
    tutor = Tutor(LocalSource(a.local) if a.local else WikipediaSource(), ClaudeLLM(effort=a.effort))
    r = tutor.animate(a.text) if a.animate else tutor.lesson(a.text) if a.lesson else tutor.ask(a.text)
    print(json.dumps(_pack(r), indent=2))

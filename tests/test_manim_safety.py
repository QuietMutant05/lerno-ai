import pytest

from lerno.manim_safety import validate_manim

GOOD = '''from manim import *


class ConceptScene(Scene):
    def construct(self):
        dot = Dot()
        self.play(Create(dot))
        self.play(dot.animate.shift(RIGHT))
'''


def test_valid_scene_passes():
    r = validate_manim(GOOD, "ConceptScene")
    assert r.ok, r.errors


@pytest.mark.parametrize("snippet,expected", [
    ("import os", "import of 'os'"),
    ("from subprocess import run", "import from 'subprocess'"),
    ("x = open('/etc/passwd')", "call to 'open'"),
    ("x = eval('1+1')", "call to 'eval'"),
    ("x = ().__class__.__bases__", "dunder attribute"),
    ("f = __import__", "use of '__import__'"),
])
def test_dangerous_code_is_rejected(snippet, expected):
    r = validate_manim(snippet + "\n" + GOOD, "ConceptScene")
    assert not r.ok and any(expected in e for e in r.errors), r.errors


def test_structure_errors():
    assert "no top-level class" in validate_manim("from manim import *\n", "ConceptScene").errors[0]
    r = validate_manim("from manim import *\nclass ConceptScene(Scene):\n    pass\n", "ConceptScene")
    assert any("construct" in e for e in r.errors)
    assert "syntax error" in validate_manim("class (:", "X").errors[0]

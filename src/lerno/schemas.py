"""Structured outputs the model must return. Every factual sentence carries the ids of the sources behind it."""
from __future__ import annotations

from pydantic import BaseModel, Field


class CitedSentence(BaseModel):
    text: str = Field(description="One sentence of the answer.")
    citations: list[int] = Field(description="Ids of the source chunks that support this sentence. Empty only "
                                             "for sentences that state no fact (for example a transition).")


class Answer(BaseModel):
    sentences: list[CitedSentence]
    not_in_sources: bool = Field(description="True when the sources do not contain the answer.")


class LessonSection(BaseModel):
    heading: str
    sentences: list[CitedSentence]


class QuizQuestion(BaseModel):
    question: str
    options: list[str]
    answer_index: int
    explanation: str
    citations: list[int]


class Lesson(BaseModel):
    title: str
    level: str
    objectives: list[str]
    sections: list[LessonSection]
    quiz: list[QuizQuestion]


class ManimScene(BaseModel):
    scene_name: str = Field(description="Name of the Scene subclass to render.")
    code: str = Field(description="A complete Python file that imports from manim and defines the scene.")
    narration: list[str] = Field(description="Short narration lines, in order, one per animation step.")

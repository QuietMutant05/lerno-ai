"""LLM access. `ClaudeLLM` calls the Claude API with structured outputs; `FakeLLM` replays canned outputs in tests.

Credentials are never stored in this repo. On your own machine run `ant auth login` (browser sign-in), or set
the ANTHROPIC_API_KEY environment variable; `anthropic.Anthropic()` picks up either automatically.
"""
from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Protocol, TypeVar

from pydantic import BaseModel

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

# Sonnet is a good speed/cost balance for an interactive tutor; set LERNO_MODEL to use any other Claude model.
DEFAULT_MODEL = os.environ.get("LERNO_MODEL", "claude-sonnet-5-5")


class LLM(Protocol):
    def generate(self, system: str, prompt: str, schema: type[T]) -> T: ...


class RefusedError(RuntimeError):
    """The model (and its fallback) declined the request."""


class ClaudeLLM:
    def __init__(self, model: str | None = None, effort: str = "medium", max_tokens: int = 8000, client=None):
        import anthropic

        self.client = client or anthropic.Anthropic()
        self.model, self.effort, self.max_tokens = model or DEFAULT_MODEL, effort, max_tokens

    def generate(self, system: str, prompt: str, schema: type[T]) -> T:
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
            output_config={"effort": self.effort},
            # If a safety classifier declines, the API retries on a fallback model inside the same call.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise RefusedError("the model declined this request")
        if response.stop_reason == "max_tokens":
            raise RuntimeError("output was cut off: raise max_tokens")
        if response.parsed_output is None:
            raise RuntimeError("no structured output returned")
        return response.parsed_output


class FakeLLM:
    """Returns queued outputs (or calls a function) so the pipeline can be tested without network or keys."""

    def __init__(self, outputs: list[BaseModel | Callable[[str, str], BaseModel]]):
        self.outputs, self.calls = list(outputs), []

    def generate(self, system: str, prompt: str, schema: type[T]) -> T:
        self.calls.append({"system": system, "prompt": prompt, "schema": schema.__name__})
        out = self.outputs.pop(0)
        out = out(system, prompt) if callable(out) else out
        assert isinstance(out, schema), f"FakeLLM queued {type(out).__name__}, pipeline asked for {schema.__name__}"
        return out

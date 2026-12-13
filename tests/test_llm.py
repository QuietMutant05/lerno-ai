"""Checks the real Claude client builds the right request and parses the reply, with no network or key."""
import json

import anthropic
import pytest

from lerno.llm import ClaudeLLM, RefusedError
from lerno.schemas import Answer

try:
    import httpx2 as hx  # anthropic SDK >= 1.0 is built on httpx2
except ImportError:  # pragma: no cover
    import httpx as hx


def _client(stop_reason="end_turn", seen=None):
    def handler(req):
        if seen is not None:
            seen.update(headers=dict(req.headers), body=json.loads(req.content))
        out = {"sentences": [{"text": "Hi.", "citations": [0]}], "not_in_sources": False}
        return hx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
            "content": [{"type": "text", "text": json.dumps(out)}], "stop_reason": stop_reason,
            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
    return anthropic.Anthropic(api_key="test", http_client=anthropic.DefaultHttpxClient(transport=hx.MockTransport(handler)))


def test_request_shape_and_parsing():
    seen = {}
    out = ClaudeLLM(model="claude-sonnet-5-5", client=_client(seen=seen), effort="high").generate("system text", "prompt text", Answer)
    assert out.sentences[0].citations == [0]
    body = seen["body"]
    assert body["model"] == "claude-sonnet-5-5" and body["system"] == "system text"
    assert body["output_config"]["effort"] == "high" and "format" in body["output_config"]
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in seen["headers"]["anthropic-beta"]
    assert "thinking" not in body  # adaptive by default; depth is set with effort


def test_refusal_raises():
    with pytest.raises(RefusedError):
        ClaudeLLM(client=_client(stop_reason="refusal")).generate("s", "p", Answer)

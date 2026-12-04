"""Tests for LLM review module."""

import json
import sys
from unittest.mock import MagicMock, patch

import httpx
import pytest

from borderless.evaluator import evaluate
from borderless.llm_review import (
    _call_anthropic,
    _call_openai_compatible,
    llm_review,
)

MINIMAL_PROFILE = {
    "name": "Test User",
    "nationality": "Indian",
    "field": "Machine Learning",
    "education": [
        {"degree": "Doctor of Philosophy in CS", "institution": "Test University", "year": 2027},
    ],
}




def test_llm_review_unknown_provider():
    report = evaluate(MINIMAL_PROFILE)
    with pytest.raises(ValueError, match="Unknown provider"):
        llm_review(report, MINIMAL_PROFILE, provider="invalid")


@pytest.mark.parametrize(("provider", "sdk"), [("openrouter", "openai"), ("anthropic", "anthropic")])
def test_review_reports_missing_optional_sdk(monkeypatch, provider, sdk):
    monkeypatch.setitem(sys.modules, sdk, None)
    with pytest.raises(ValueError, match=r"borderless\[review\]"):
        llm_review(evaluate(MINIMAL_PROFILE), MINIMAL_PROFILE, provider=provider)


@pytest.mark.parametrize("key_env,base_url", [
    ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"),
    ("DEEPSEEK_API_KEY", "https://api.deepseek.com"),
])
def test_missing_provider_key_never_falls_back_to_openai(monkeypatch, key_env, base_url):
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-openai-key")
    for missing in (None, "", "   "):
        if missing is None:
            monkeypatch.delenv(key_env, raising=False)
        else:
            monkeypatch.setenv(key_env, missing)
        with pytest.raises(ValueError, match=key_env):
            _call_openai_compatible("review", "test-model", base_url, key_env)


@pytest.mark.parametrize("empty_content", [None, "   \n"])
def test_reasoning_without_a_final_answer_is_rejected(monkeypatch, empty_content):
    import openai

    real_client = openai.OpenAI
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    response = {
        "id": "reasoning-only", "object": "chat.completion", "created": 0,
        "model": "deepseek/deepseek-v4-flash",
        "choices": [{"index": 0, "finish_reason": "length", "message": {
            "role": "assistant", "content": empty_content,
            "reasoning": "Unfinished internal reasoning, not a visa review",
        }}],
    }
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=response))) as transport:
        monkeypatch.setattr(openai, "OpenAI", lambda **kw: real_client(**kw, http_client=transport))
        with pytest.raises(ValueError, match="no content"):
            llm_review(evaluate(MINIMAL_PROFILE), MINIMAL_PROFILE)


@pytest.mark.parametrize("key", [None, "", "   "])
def test_anthropic_rejects_missing_api_key_before_creating_client(monkeypatch, key):
    if key is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    else:
        monkeypatch.setenv("ANTHROPIC_API_KEY", key)

    with patch("anthropic.Anthropic") as client:
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            _call_anthropic("review", "test-model")
    client.assert_not_called()


@patch("anthropic.Anthropic")
def test_call_anthropic_skips_thinking_blocks(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "selected-provider-key")
    thinking = MagicMock(type="thinking")
    text = MagicMock(type="text", text="Final answer")
    mock_anthropic.return_value.messages.create.return_value = MagicMock(content=[thinking, text])
    assert _call_anthropic("user msg", "claude-sonnet-5") == "Final answer"
    mock_anthropic.assert_called_once_with(api_key="selected-provider-key")


@patch("anthropic.Anthropic")
def test_call_anthropic_no_text_blocks_raises(mock_anthropic, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    mock_anthropic.return_value.messages.create.return_value = MagicMock(
        content=[MagicMock(type="thinking")]
    )
    with pytest.raises(ValueError, match="no text blocks"):
        _call_anthropic("user msg", "claude-sonnet-5")


@pytest.mark.parametrize("provider,key_env,host,expected_body", [
    ("openrouter", "OPENROUTER_API_KEY", "openrouter.ai", {"reasoning": {"enabled": False}}),
    ("deepseek", "DEEPSEEK_API_KEY", "api.deepseek.com", {"thinking": {"type": "disabled"}}),
    ("openai", "OPENAI_API_KEY", "api.openai.com", {}),
])
def test_only_selected_credential_reaches_the_provider(monkeypatch, provider, key_env, host, expected_body):
    import openai
    real_client = openai.OpenAI
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-openai-key")
    monkeypatch.setenv(key_env, "selected-provider-key")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    requests = []
    bodies = []
    def respond(request):
        requests.append((request.url.host, request.headers["authorization"]))
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "offline", "object": "chat.completion", "created": 0, "model": "offline",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": "Analysis"},
                         "finish_reason": "stop"}],
        })
    with httpx.Client(transport=httpx.MockTransport(respond)) as transport:
        monkeypatch.setattr(openai, "OpenAI", lambda **kw: real_client(**kw, http_client=transport))
        llm_review(evaluate(MINIMAL_PROFILE), MINIMAL_PROFILE, provider=provider)
    assert requests == [(host, "Bearer selected-provider-key")]
    assert len(bodies) == 1
    for key, value in expected_body.items():
        assert bodies[0].get(key) == value
    if not expected_body:
        assert "reasoning" not in bodies[0]
        assert "thinking" not in bodies[0]

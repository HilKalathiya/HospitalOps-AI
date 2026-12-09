"""LLM provider presets (Groq / Ollama), rate-limit retry, fallback, and planner degradation."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
import pytest

from app.agents.planner import AgentPlanner
from app.core.config import Settings
from app.knowledge.generation import provider as provider_mod
from app.knowledge.generation.provider import (
    FallbackLLMProvider,
    LLMMessage,
    LLMProvider,
    MockLLMProvider,
    OpenAICompatibleProvider,
)
from app.knowledge.generation.service import create_default_llm_provider

MSG = [LLMMessage(role="user", content="Reply in JSON.")]


def _settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg]


# ── Factory presets ───────────────────────────────────────────────────────────


def test_default_is_mock() -> None:
    assert isinstance(create_default_llm_provider(_settings()), MockLLMProvider)


def test_groq_without_key_uses_mock_not_a_broken_client() -> None:
    assert isinstance(create_default_llm_provider(_settings(llm_provider="groq")), MockLLMProvider)


def test_groq_preset() -> None:
    p = create_default_llm_provider(_settings(llm_provider="groq", groq_api_key="k"))
    assert isinstance(p, OpenAICompatibleProvider)
    assert p.provider_name == "groq" and p.model_name == "llama-3.3-70b-versatile"
    assert p._base_url == "https://api.groq.com/openai/v1"


def test_ollama_preset_and_groq_fallback_chain() -> None:
    p = create_default_llm_provider(_settings(llm_provider="ollama", ollama_model="qwen2.5:7b"))
    assert p.provider_name == "ollama" and p.model_name == "qwen2.5:7b"
    assert p._base_url == "http://localhost:11434/v1"
    chain = create_default_llm_provider(_settings(llm_provider="groq", groq_api_key="k", llm_fallback="ollama"))
    assert isinstance(chain, FallbackLLMProvider)
    assert [x.provider_name for x in chain._providers] == ["groq", "ollama"]
    no_key = create_default_llm_provider(_settings(llm_provider="groq", llm_fallback="ollama"))
    assert no_key.provider_name == "ollama"


def test_llm_provider_overrides_legacy_rag_setting() -> None:
    p = create_default_llm_provider(_settings(rag_llm_provider="openai_compatible", llm_provider="mock"))
    assert isinstance(p, MockLLMProvider)


# ── HTTP behaviour (in-process transport, no network) ─────────────────────────


def _ok(content: str = '{"ok": true}') -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                                     "usage": {"total_tokens": 5}})


@pytest.fixture
def transport(monkeypatch: pytest.MonkeyPatch):
    calls: list[httpx.Request] = []
    script: list[httpx.Response] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return script.pop(0)

    real = httpx.AsyncClient

    def client(*a: Any, **kw: Any) -> httpx.AsyncClient:
        kw["transport"] = httpx.MockTransport(handler)
        return real(*a, **kw)

    monkeypatch.setattr(provider_mod.httpx, "AsyncClient", client)
    return calls, script


def test_request_shape_and_auth(transport) -> None:
    calls, script = transport
    script.append(_ok())
    p = OpenAICompatibleProvider(base_url="https://api.groq.com/openai/v1", api_key="secret", model_name="m", name="groq")
    text, usage, _ = asyncio.run(p.generate(MSG))
    assert text == '{"ok": true}' and usage == {"total_tokens": 5}
    req = calls[0]
    assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer secret"
    body = json.loads(req.content)
    assert body["model"] == "m" and body["response_format"] == {"type": "json_object"}


def test_rate_limit_retried_once_when_wait_is_short(transport) -> None:
    calls, script = transport
    script += [httpx.Response(429, headers={"retry-after": "0"}, text="slow down"), _ok()]
    p = OpenAICompatibleProvider(base_url="http://x/v1", model_name="m")
    text, _, _ = asyncio.run(p.generate(MSG))
    assert text == '{"ok": true}' and len(calls) == 2


def test_rate_limit_not_retried_when_wait_is_long(transport) -> None:
    calls, script = transport
    script.append(httpx.Response(429, headers={"retry-after": "60"}, text="slow down"))
    p = OpenAICompatibleProvider(base_url="http://x/v1", model_name="m")
    with pytest.raises(RuntimeError, match="429"):
        asyncio.run(p.generate(MSG))
    assert len(calls) == 1


def test_fallback_uses_next_provider_and_reports_it(transport) -> None:
    calls, script = transport
    script += [httpx.Response(500, text="down"), _ok('{"from": "ollama"}')]
    chain = FallbackLLMProvider([
        OpenAICompatibleProvider(base_url="https://g/v1", model_name="big", name="groq"),
        OpenAICompatibleProvider(base_url="http://o/v1", model_name="small", name="ollama"),
    ])
    text, _, meta = asyncio.run(chain.generate(MSG))
    assert json.loads(text) == {"from": "ollama"}
    assert chain.provider_name == "ollama" and chain.model_name == "small"
    assert meta["fallback_from"][0].startswith("groq")


# ── Planner keeps working when the model is down ──────────────────────────────


class _Down(LLMProvider):
    provider_name = "groq"  # type: ignore[assignment]
    model_name = "x"  # type: ignore[assignment]

    async def generate(self, *a: Any, **kw: Any):  # type: ignore[override]
        raise RuntimeError("Provider returned error status 503")

    async def check_health(self) -> bool:
        return False


def test_planner_degrades_to_rule_based_plan_instead_of_error_text() -> None:
    planner = AgentPlanner(_Down(), [])
    d = asyncio.run(planner.plan_next_action("What's the weather?", [], 1))
    assert d.decision == "FINAL_ANSWER"
    assert "provider error" not in d.answer
    assert any("rule-based" in x for x in d.limitations)


def test_synthesis_unwraps_json_mode_answer() -> None:
    from app.agents.response_generator import _answer_from_json

    assert _answer_from_json('{"answer": "ICU is 91% full."}') == "ICU is 91% full."
    assert _answer_from_json('```json\n{"response": "ok"}\n```') == "ok"
    assert _answer_from_json("Plain text answer") == "Plain text answer"


def test_production_refuses_default_jwt_secret_and_accepts_tls_redis() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        _settings(app_env="production")
    s = _settings(app_env="production", jwt_secret_key="x" * 40, redis_url="rediss://default:p@h:6379")
    assert s.is_production and s.redis_url.startswith("rediss://")

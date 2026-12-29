# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Provider selection, FOSS base URLs, and Grok token isolation."""
from langgraph_agents.grok_subscription import GrokSubscriptionBackend, _host_allowed
from langgraph_agents.llm_node import (
    BACKENDS,
    PROVIDER_PRESETS,
    UniversalBackend,
    describe_backend,
    get_backend,
    make_provider_backend,
    watch_backend,
)


def test_foss_presets_are_first_class():
    for name in ("ollama", "llamacpp", "vllm", "openai-compat", "shieldstral"):
        assert name in PROVIDER_PRESETS
        assert name in BACKENDS


def test_hosted_presets_are_first_class():
    for name in ("grok", "xai", "openai", "anthropic", "openrouter"):
        assert name in BACKENDS


def test_ollama_needs_no_api_key(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    b = make_provider_backend("ollama")
    assert isinstance(b, UniversalBackend)
    assert b.base_url == "http://127.0.0.1:11434/v1"
    assert b.api_key == ""
    assert b.model == "llama3"


def test_ollama_base_url_and_model_from_env(monkeypatch):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11435/v1/")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5")
    b = make_provider_backend("ollama")
    assert b.base_url == "http://127.0.0.1:11435/v1"
    assert b.model == "qwen2.5"


def test_openai_compat_requires_base_url(monkeypatch):
    monkeypatch.delenv("OPENAI_COMPAT_BASE_URL", raising=False)
    try:
        make_provider_backend("openai-compat")
        assert False, "expected missing base URL"
    except ValueError as exc:
        assert "base URL" in str(exc)


def test_openai_compat_optional_key(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPAT_BASE_URL", "http://127.0.0.1:9000/v1")
    monkeypatch.setenv("OPENAI_COMPAT_MODEL", "foss-7b")
    monkeypatch.delenv("OPENAI_COMPAT_API_KEY", raising=False)
    b = make_provider_backend("openai-compat")
    assert b.base_url == "http://127.0.0.1:9000/v1"
    assert b.model == "foss-7b"
    assert b.api_key == ""


def test_local_backend_does_not_inherit_grok_token(monkeypatch):
    monkeypatch.setenv("GROK_ACCESS_TOKEN", "subscription-secret")
    b = make_provider_backend("ollama")
    assert b.api_key != "subscription-secret"
    assert "subscription-secret" not in (b.api_key or "")


def test_grok_factory_returns_subscription_backend():
    b = make_provider_backend("grok")
    assert isinstance(b, GrokSubscriptionBackend)


def test_subscription_token_never_allowed_off_origin():
    assert _host_allowed("https://cli-chat-proxy.grok.com/v1")
    assert not _host_allowed("http://127.0.0.1:11434/v1")
    assert not _host_allowed("https://api.openai.com/v1")
    assert not _host_allowed("https://openrouter.ai/api/v1")


def test_watch_backend_two_tier(monkeypatch):
    monkeypatch.setenv("PUNCTIM_TRIAGE_BACKEND", "ollama")
    monkeypatch.setenv("PUNCTIM_ESCALATE_BACKEND", "grok")
    assert watch_backend(escalate=False) is get_backend("ollama")
    assert watch_backend(escalate=True) is get_backend("grok")
    assert watch_backend(override="echo") is get_backend("echo")


def test_describe_backend_includes_model():
    assert "ollama/" in describe_backend("ollama")
    assert describe_backend("echo") == "echo"

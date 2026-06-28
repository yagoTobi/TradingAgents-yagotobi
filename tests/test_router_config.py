import asyncio

import pytest

from web.backend import router_config


@pytest.mark.unit
def test_openai_unconfigured_without_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    configured, reason = router_config._provider_availability("openai")

    assert configured is False
    assert "OPENAI_API_KEY" in reason


@pytest.mark.unit
def test_openai_configured_with_api_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    configured, reason = router_config._provider_availability("openai")

    assert configured is True
    assert reason is None


@pytest.mark.unit
def test_models_include_provider_availability(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    payload = asyncio.run(router_config.get_models())

    assert payload["providers"]["bedrock"]["configured"] is True
    assert payload["providers"]["anthropic"]["configured"] is False
    assert "reason" in payload["providers"]["anthropic"]

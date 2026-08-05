"""Shared pytest fixtures that prevent CI hangs when API keys are absent."""

import os
import socket
from unittest.mock import MagicMock, patch

import pytest


def pytest_configure(config):
    for marker in ("unit", "integration", "smoke"):
        config.addinivalue_line("markers", f"{marker}: {marker}-level tests")


# ── Deterministic-gate network denial ───────────────────────────────────────
# Backstop for the mandatory cockpit-m3 CI gate: a real outbound INET socket
# fails loudly so a forgotten mock can never silently reach the internet.
# Loopback (127.0.0.0/8, ::1, localhost) + AF_UNIX stay open for the FastAPI
# TestClient and local SQLite. Scoped to the m3 modules below on purpose —
# enabling it repo-wide breaks two PRE-EXISTING live suites unrelated to m3
# (test_data_vendors @integration EODHD, test_structured_agents StockTwits).

_REAL_SOCKET_CONNECT = socket.socket.connect
_REAL_SOCKET_CONNECT_EX = socket.socket.connect_ex
_REAL_CREATE_CONNECTION = socket.create_connection

_LOOPBACK_HOSTS = frozenset(
    {"127.0.0.1", "0.0.0.0", "::1", "0:0:0:0:0:0:0:1", "localhost", ""}
)

_NETWORK_DENIED_MODULES = frozenset(
    {
        "test_news_store.py",
        "test_youtube_ingest.py",
        "test_transcripts.py",
        "test_dataroma.py",
        "test_summarize.py",
        "test_news_backfill.py",
        "test_wallet_crossref.py",
        "test_digest_endpoints.py",
        "test_network_denial.py",
    }
)


class BlockedNetworkError(Exception):
    # Subclasses Exception (not OSError) so it is not swallowed by the
    # except-OSError/ConnectionError handlers that wrap real network I/O.
    def __init__(self, host, address):
        super().__init__(
            f"Blocked real network access to host={host!r} (address={address!r}). "
            "The cockpit-m3 deterministic gate forbids live sockets — mock this "
            "external I/O (loopback/AF_UNIX are allowed for TestClient + sqlite)."
        )


def _host_is_loopback(host) -> bool:
    if host is None:
        return True
    text = str(host)
    if text in _LOOPBACK_HOSTS:
        return True
    if text.startswith("127."):
        return True
    return False


def _guarded_connect(self, address):
    family = getattr(self, "family", None)
    if family in (socket.AF_INET, socket.AF_INET6):
        host = address[0] if isinstance(address, tuple) and address else None
        if not _host_is_loopback(host):
            raise BlockedNetworkError(host, address)
    return _REAL_SOCKET_CONNECT(self, address)


def _guarded_connect_ex(self, address):
    family = getattr(self, "family", None)
    if family in (socket.AF_INET, socket.AF_INET6):
        host = address[0] if isinstance(address, tuple) and address else None
        if not _host_is_loopback(host):
            raise BlockedNetworkError(host, address)
    return _REAL_SOCKET_CONNECT_EX(self, address)


def _guarded_create_connection(address, *args, **kwargs):
    host = address[0] if isinstance(address, tuple) and address else None
    if not _host_is_loopback(host):
        raise BlockedNetworkError(host, address)
    return _REAL_CREATE_CONNECTION(address, *args, **kwargs)


@pytest.fixture(autouse=True)
def _deny_external_network(request, monkeypatch):
    module_path = getattr(request, "path", None)
    module_name = module_path.name if module_path is not None else ""
    if module_name not in _NETWORK_DENIED_MODULES:
        yield
        return
    monkeypatch.setattr(socket.socket, "connect", _guarded_connect, raising=True)
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex, raising=True)
    monkeypatch.setattr(socket, "create_connection", _guarded_create_connection, raising=True)
    yield


_API_KEY_ENV_VARS = (
    "OPENAI_API_KEY",
    "GOOGLE_API_KEY",
    "ANTHROPIC_API_KEY",
    "XAI_API_KEY",
    "DEEPSEEK_API_KEY",
    "DASHSCOPE_API_KEY",
    "DASHSCOPE_CN_API_KEY",
    "ZHIPU_API_KEY",
    "ZHIPU_CN_API_KEY",
    "MINIMAX_API_KEY",
    "MINIMAX_CN_API_KEY",
    "OPENROUTER_API_KEY",
    "AZURE_OPENAI_API_KEY",
    "ALPHA_VANTAGE_API_KEY",
    "FINNHUB_API_KEY",
    "EODHD_API_KEY",
    "TWITTER_BEARER_TOKEN",
)


@pytest.fixture(autouse=True)
def _dummy_api_keys(monkeypatch):
    for env_var in _API_KEY_ENV_VARS:
        # `or` not a .get default: an env var present but empty (e.g. a key left
        # blank in a .env copied from .env.example) must still get the placeholder.
        monkeypatch.setenv(env_var, os.environ.get(env_var) or "placeholder")


@pytest.fixture(autouse=True)
def _isolate_config():
    """Reset the global dataflows config before and after each test.

    ``set_config`` merges (it never clears keys absent from the override), so a
    test that sets e.g. ``tool_vendors`` would otherwise leak into later tests
    and make routing behavior order-dependent. Replace the global outright so
    every test starts from a clean DEFAULT_CONFIG.
    """
    import copy

    import tradingagents.dataflows.config as config_module
    import tradingagents.default_config as default_config

    config_module._config = copy.deepcopy(default_config.DEFAULT_CONFIG)
    yield
    config_module._config = copy.deepcopy(default_config.DEFAULT_CONFIG)


@pytest.fixture()
def mock_llm_client():
    client = MagicMock()
    client.get_llm.return_value = MagicMock()
    with patch(
        "tradingagents.llm_clients.factory.create_llm_client",
        return_value=client,
    ):
        yield client

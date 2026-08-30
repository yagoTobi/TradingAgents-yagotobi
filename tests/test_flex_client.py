from __future__ import annotations

import pytest
import requests

from tradingagents.dataflows.ibkr import flex_client


@pytest.mark.unit
def test_send_request_error_does_not_expose_token(monkeypatch):
    secret = "secret-flex-token-value"
    error = requests.RequestException(
        f"failed https://example.test/?t={secret}&q=123"
    )
    monkeypatch.setattr(flex_client.requests, "get", lambda *args, **kwargs: (_ for _ in ()).throw(error))

    with pytest.raises(flex_client.FlexError) as caught:
        flex_client._send_request(secret, 123)

    assert secret not in str(caught.value)


@pytest.mark.unit
def test_get_statement_error_does_not_expose_token(monkeypatch):
    secret = "secret-flex-token-value"
    error = requests.RequestException(
        f"failed https://example.test/?t={secret}&q=ref"
    )
    monkeypatch.setattr(flex_client.requests, "get", lambda *args, **kwargs: (_ for _ in ()).throw(error))

    with pytest.raises(flex_client.FlexError) as caught:
        flex_client._get_statement(secret, "ref")

    assert secret not in str(caught.value)

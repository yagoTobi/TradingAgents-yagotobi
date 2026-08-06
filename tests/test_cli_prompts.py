"""Behaviour tests for cli/prompts.py validation/normalization branches.

Interactive input is injected by monkeypatching ``typer.prompt`` — the
interactive questionary prompts and the network-touching announcement fetch in
``get_user_selections`` are deliberately out of scope. Only the pure
validation/normalization logic is exercised.
"""

import pytest

import cli.prompts as prompts

pytestmark = pytest.mark.unit


def _prompt_returning(*values):
    """Return a fake typer.prompt that yields the given values in order."""
    it = iter(values)

    def fake(*args, **kwargs):
        return next(it)

    return fake


def test_get_ticker_returns_prompt_value(monkeypatch):
    monkeypatch.setattr(prompts.typer, "prompt", _prompt_returning("SPY"))
    assert prompts.get_ticker() == "SPY"


def test_get_analysis_date_accepts_valid_past_date(monkeypatch):
    monkeypatch.setattr(prompts.typer, "prompt", _prompt_returning("2020-01-01"))
    assert prompts.get_analysis_date() == "2020-01-01"


def test_get_analysis_date_rejects_future_then_accepts_valid(monkeypatch):
    # First a future date (rejected), then a valid past date.
    monkeypatch.setattr(
        prompts.typer, "prompt", _prompt_returning("2999-12-31", "2020-01-01")
    )
    assert prompts.get_analysis_date() == "2020-01-01"


def test_get_analysis_date_rejects_bad_format_then_accepts_valid(monkeypatch):
    monkeypatch.setattr(
        prompts.typer, "prompt", _prompt_returning("not-a-date", "2020-06-15")
    )
    assert prompts.get_analysis_date() == "2020-06-15"


def test_question_box_includes_default_hint():
    with prompts.console.capture() as cap:
        prompts.console.print(prompts._question_box("Title", "Prompt body", "SPY"))
    text = cap.get()

    assert "Title" in text
    assert "Prompt body" in text
    assert "Default: SPY" in text


def test_question_box_without_default_omits_hint():
    with prompts.console.capture() as cap:
        prompts.console.print(prompts._question_box("Title", "Prompt body"))
    text = cap.get()

    assert "Title" in text
    assert "Default:" not in text

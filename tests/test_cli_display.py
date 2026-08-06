"""Behaviour tests for cli/display.py Rich rendering.

Assertions are on the *rendered text* (captured to a StringIO-backed Console),
never on Rich object internals. Each public function gets a happy path plus,
where meaningful, an empty-state path.
"""

from io import StringIO
from types import SimpleNamespace

import pytest
from rich.console import Console
from rich.layout import Layout

from cli.buffer import MessageBuffer
from cli.display import create_layout, format_tokens, update_display

pytestmark = pytest.mark.unit


def _render(renderable, width=120, height=40):
    buf = StringIO()
    Console(file=buf, width=width, height=height, no_color=True).print(renderable)
    return buf.getvalue()


def test_create_layout_builds_named_regions():
    layout = create_layout()

    assert isinstance(layout, Layout)
    # All addressable regions exist (indexing raises KeyError otherwise).
    for name in ("header", "main", "footer", "progress", "messages", "analysis"):
        assert layout[name].name == name


def test_format_tokens_scales_thousands():
    assert format_tokens(1500) == "1.5k"
    assert format_tokens(1000) == "1.0k"


def test_format_tokens_below_thousand_is_plain():
    assert format_tokens(999) == "999"
    assert format_tokens(0) == "0"


def test_update_display_empty_state_shows_waiting_placeholder():
    layout = create_layout()
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])

    update_display(layout, buffer)
    text = _render(layout)

    assert "Waiting for analysis report" in text
    assert "TradingAgents" in text  # header rendered
    assert "Progress" in text        # progress panel rendered


def test_update_display_happy_state_shows_report_and_footer_stats():
    layout = create_layout()
    buffer = MessageBuffer()
    buffer.init_for_analysis(["market"])
    buffer.current_report = "### Market Analysis\nStrong uptrend confirmed."
    buffer.update_agent_status("Market Analyst", "in_progress")
    buffer.add_message("System", "boot sequence")

    stats_handler = SimpleNamespace(
        get_stats=lambda: {
            "llm_calls": 2,
            "tool_calls": 3,
            "tokens_in": 1500,
            "tokens_out": 500,
            "cost_usd": 0.12,
        }
    )
    update_display(layout, buffer, stats_handler=stats_handler)
    text = _render(layout)

    assert "Market Analysis" in text
    assert "Strong uptrend confirmed." in text
    assert "LLM: 2" in text
    assert "1.5k" in text          # format_tokens applied to tokens_in
    assert "$0.12" in text          # cost formatting branch

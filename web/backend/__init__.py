"""Web backend package.

Load the repository ``.env`` at package import so the ``DEFAULT_CONFIG``
env-var overlay (evaluated at import time in ``tradingagents.default_config``)
sees ``NEWS_SUMMARY_PROVIDER`` / ``NEWS_SUMMARY_MODEL`` in the web worker
process. Python imports this package before ``web.backend.main``, which in turn
imports the routers that pull in ``default_config`` -- so loading here
guarantees the environment is populated before that overlay is read, regardless
of import ordering.

``tradingagents/__init__`` also loads ``.env`` via ``find_dotenv(usecwd=True)``,
but that resolves relative to the process CWD and only fires once a
``tradingagents.*`` module is first imported. The digest summariser's 25
within-2ms OpenAI failures on 2026-07-27 are the failure mode when that overlay
misses: an unset ``news_summary_provider`` falls through to the module default.
Anchoring the path to this file (``parents[2]`` == repo root) makes the load
CWD-independent. ``override=False`` so an explicitly exported value always wins.
"""
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)

import threading
from typing import Any, Dict, List, Optional
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_core.messages import AIMessage

from tradingagents.llm_clients.pricing import compute_cost


def _model_from_serialized(serialized: Optional[Dict[str, Any]]) -> Optional[str]:
    """Extract model identifier from a chat-model start payload.

    LangChain hands the callback a ``serialized`` dict whose ``kwargs`` carry
    the model identifier. ChatBedrockConverse uses ``model_id``; ChatAnthropic
    / ChatOpenAI use ``model`` or ``model_name``. We try them all.
    """
    if not isinstance(serialized, dict):
        return None
    inner = serialized.get("kwargs") or {}
    for key in ("model_id", "model", "model_name"):
        v = inner.get(key)
        if v:
            return str(v)
    return None


class StatsCallbackHandler(BaseCallbackHandler):
    """Tracks LLM calls, tool calls, token usage, and USD cost across a run."""

    def __init__(self, provider: Optional[str] = None) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._provider = provider
        # run_id -> model_id captured at on_chat_model_start so on_llm_end
        # can price the same call. langchain doesn't pass model info to end.
        self._run_models: Dict[UUID, str] = {}
        self.llm_calls = 0
        self.tool_calls = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.cost_usd = 0.0

    def _record_start(self, serialized: Dict[str, Any], run_id: Optional[UUID]) -> None:
        model = _model_from_serialized(serialized)
        with self._lock:
            self.llm_calls += 1
            if run_id is not None and model:
                self._run_models[run_id] = model

    def on_llm_start(
        self,
        serialized: Dict[str, Any],
        prompts: List[str],
        *,
        run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._record_start(serialized, run_id)

    def on_chat_model_start(
        self,
        serialized: Dict[str, Any],
        messages: List[List[Any]],
        *,
        run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        self._record_start(serialized, run_id)

    def on_llm_end(
        self,
        response: LLMResult,
        *,
        run_id: Optional[UUID] = None,
        **kwargs: Any,
    ) -> None:
        try:
            generation = response.generations[0][0]
        except (IndexError, TypeError):
            return

        usage_metadata = None
        if hasattr(generation, "message"):
            message = generation.message
            if isinstance(message, AIMessage) and hasattr(message, "usage_metadata"):
                usage_metadata = message.usage_metadata

        if not usage_metadata:
            with self._lock:
                if run_id is not None:
                    self._run_models.pop(run_id, None)
            return

        tokens_in = usage_metadata.get("input_tokens", 0)
        tokens_out = usage_metadata.get("output_tokens", 0)

        with self._lock:
            model_id = self._run_models.pop(run_id, None) if run_id is not None else None

        cost = compute_cost(self._provider, model_id, tokens_in, tokens_out)

        with self._lock:
            self.tokens_in += tokens_in
            self.tokens_out += tokens_out
            self.cost_usd += cost

    def on_tool_start(
        self,
        serialized: Dict[str, Any],
        input_str: str,
        **kwargs: Any,
    ) -> None:
        with self._lock:
            self.tool_calls += 1

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "llm_calls": self.llm_calls,
                "tool_calls": self.tool_calls,
                "tokens_in": self.tokens_in,
                "tokens_out": self.tokens_out,
                "cost_usd": round(self.cost_usd, 4),
            }

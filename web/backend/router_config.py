from fastapi import APIRouter

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients.model_catalog import MODEL_OPTIONS

router = APIRouter()


@router.get("/config/models")
async def get_models():
    result = {}
    for provider, modes in MODEL_OPTIONS.items():
        result[provider] = {
            mode: [{"label": label, "value": value} for label, value in options]
            for mode, options in modes.items()
        }
    return {"providers": result}


@router.get("/config/defaults")
async def get_defaults():
    """Return the active default provider/model used by ``analyze --default``.

    Drives the PoweredByBadge (header chip + setup hero) so the UI advertises
    which LLM is doing the heavy lifting without forcing the user to peek at
    config files. Mirrors the same env-overridable defaults the CLI uses.
    """
    return {
        "provider": DEFAULT_CONFIG["default_llm_provider"],
        "deep_think_llm": DEFAULT_CONFIG["default_deep_think_llm"],
        "quick_think_llm": DEFAULT_CONFIG["default_quick_think_llm"],
    }

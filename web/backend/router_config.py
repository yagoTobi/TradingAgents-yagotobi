import os

from fastapi import APIRouter

from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.llm_clients.model_catalog import MODEL_OPTIONS

router = APIRouter()

_PROVIDER_ENV_REQUIREMENTS = {
    "openai": ("OPENAI_API_KEY",),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "google": ("GOOGLE_API_KEY",),
    "xai": ("XAI_API_KEY",),
    "deepseek": ("DEEPSEEK_API_KEY",),
    "qwen": ("DASHSCOPE_API_KEY",),
    "glm": ("ZHIPU_API_KEY",),
    "openrouter": ("OPENROUTER_API_KEY",),
    "azure": (
        "AZURE_OPENAI_API_KEY",
        "AZURE_OPENAI_ENDPOINT",
        "AZURE_OPENAI_DEPLOYMENT_NAME",
        "OPENAI_API_VERSION",
    ),
}


def _provider_availability(provider: str) -> tuple[bool, str | None]:
    """Return whether the web UI should offer a provider for new jobs."""
    provider = provider.lower()

    if provider == "bedrock":
        has_aws_runtime = any(
            os.getenv(name)
            for name in (
                "AWS_REGION",
                "AWS_DEFAULT_REGION",
                "AWS_CONTAINER_CREDENTIALS_RELATIVE_URI",
                "AWS_CONTAINER_CREDENTIALS_FULL_URI",
            )
        )
        if has_aws_runtime or DEFAULT_CONFIG["default_llm_provider"] == "bedrock":
            return True, None
        return False, "AWS credentials/region not detected"

    if provider == "ollama":
        if DEFAULT_CONFIG.get("default_backend_url"):
            return True, None
        return False, "Backend URL not configured"

    required = _PROVIDER_ENV_REQUIREMENTS.get(provider)
    if not required:
        return False, "Provider availability is unknown"

    missing = [name for name in required if not os.getenv(name)]
    if missing:
        return False, f"Missing {', '.join(missing)}"
    return True, None


@router.get("/config/models")
async def get_models():
    """Return the per-provider model catalogue, each annotated with its configured/availability status."""
    result = {}
    for provider, modes in MODEL_OPTIONS.items():
        configured, reason = _provider_availability(provider)
        result[provider] = {
            "configured": configured,
            "reason": reason,
            **{
                mode: [{"label": label, "value": value} for label, value in options]
                for mode, options in modes.items()
            },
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

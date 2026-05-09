from fastapi import APIRouter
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

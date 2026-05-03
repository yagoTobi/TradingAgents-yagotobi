import os
from typing import Any, Optional

from botocore.config import Config as BotoConfig
from langchain_aws import ChatBedrockConverse

from .base_client import BaseLLMClient, normalize_content
from .validators import validate_model

_DEFAULT_READ_TIMEOUT = 300

_PASSTHROUGH_KWARGS = (
    "timeout", "max_retries", "callbacks",
    "max_tokens", "temperature",
)


class NormalizedChatBedrockConverse(ChatBedrockConverse):
    """ChatBedrockConverse with normalized content output."""

    def invoke(self, input, config=None, **kwargs):
        return normalize_content(super().invoke(input, config, **kwargs))


class BedrockClient(BaseLLMClient):
    """Client for AWS Bedrock models via the Converse API.

    Uses standard AWS credentials (env vars, ~/.aws/credentials, or IAM role).
    Region is resolved from kwargs > env vars > ~/.aws/config.
    """

    def __init__(self, model: str, base_url: Optional[str] = None, **kwargs):
        super().__init__(model, base_url, **kwargs)

    def get_llm(self) -> Any:
        """Return configured ChatBedrockConverse instance."""
        self.warn_if_unknown_model()
        llm_kwargs = {"model_id": self.model}

        region = (
            self.kwargs.get("region_name")
            or os.environ.get("AWS_DEFAULT_REGION")
            or os.environ.get("AWS_REGION")
        )
        if region:
            llm_kwargs["region_name"] = region

        read_timeout = self.kwargs.get("read_timeout", _DEFAULT_READ_TIMEOUT)
        llm_kwargs["config"] = BotoConfig(read_timeout=read_timeout)

        if self.base_url:
            llm_kwargs["endpoint_url"] = self.base_url

        for key in _PASSTHROUGH_KWARGS:
            if key in self.kwargs:
                llm_kwargs[key] = self.kwargs[key]

        return NormalizedChatBedrockConverse(**llm_kwargs)

    def validate_model(self) -> bool:
        """Validate model for Bedrock."""
        return validate_model("bedrock", self.model)

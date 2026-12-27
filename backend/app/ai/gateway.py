"""LiteLLM-backed provider gateway; credentials are resolved from environment variables."""
from __future__ import annotations
import json
import os
from dataclasses import dataclass
from typing import Any, Protocol
from app.ai.model_profiles import ModelProfile

class AIGatewayError(RuntimeError):
    pass

@dataclass(frozen=True)
class AIResponse:
    content: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    provider_request_id: str | None = None

class CompletionGateway(Protocol):
    def complete(self, *, profile: ModelProfile, system_prompt: str,
                 user_payload: dict[str, Any], timeout_seconds: float | None = None,
                 max_output_tokens: int | None = None) -> AIResponse: ...

class LiteLLMGateway:
    """Provider-independent completion gateway using LiteLLM's unified interface."""
    def complete(self, *, profile: ModelProfile, system_prompt: str,
                 user_payload: dict[str, Any], timeout_seconds: float | None = None,
                 max_output_tokens: int | None = None) -> AIResponse:
        api_key = os.getenv(profile.api_key_env)
        if not api_key:
            raise AIGatewayError(
                f"AI credential environment variable '{profile.api_key_env}' is not configured"
            )
        api_base = os.getenv(profile.api_base_env) if profile.api_base_env else None
        try:
            from litellm import completion
            kwargs: dict[str, Any] = {
                "model": profile.model, "api_key": api_key,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False,
                                                           separators=(",", ":"))},
                ],
                "temperature": profile.temperature,
                "timeout": timeout_seconds or profile.timeout_seconds,
                "max_tokens": max_output_tokens or profile.max_output_tokens,
            }
            if api_base:
                kwargs["api_base"] = api_base
            if profile.json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            response = completion(**kwargs)
        except Exception as exc:
            raise AIGatewayError(f"AI provider request failed ({type(exc).__name__})") from exc
        try:
            choice = response.choices[0]
            content = choice.message.content
            usage = response.usage
            return AIResponse(
                content=content if isinstance(content, str) else "",
                model=str(getattr(response, "model", profile.model)),
                prompt_tokens=getattr(usage, "prompt_tokens", None),
                completion_tokens=getattr(usage, "completion_tokens", None),
                total_tokens=getattr(usage, "total_tokens", None),
                provider_request_id=getattr(response, "id", None),
            )
        except (AttributeError, IndexError, TypeError) as exc:
            raise AIGatewayError("AI provider returned an invalid completion response") from exc

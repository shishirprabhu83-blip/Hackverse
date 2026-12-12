from __future__ import annotations

from typing import Any, Dict

import httpx

from app.agent.providers.base import BaseLLMProvider, LLMConfigurationError
from app.agent.providers.gemini_provider import GeminiProvider
from app.agent.providers.openai_compatible_provider import OpenAICompatibleProvider
from app.core.config import Settings


def get_provider_status(settings: Settings) -> Dict[str, Any]:
    """Inspect active LLM configuration without exposing secret API key values."""
    provider = (settings.LLM_PROVIDER or "gemini").strip().lower()
    model = (settings.LLM_MODEL or "gemini-3.5-flash-lite").strip()

    if provider == "gemini":
        key = (settings.GEMINI_API_KEY or settings.GOOGLE_API_KEY or "").strip()
        is_configured = bool(key)
        msg = (
            f"Connected to Gemini ({model})."
            if is_configured
            else "GEMINI_API_KEY is not set. Add GEMINI_API_KEY in backend/.env (or switch LLM_PROVIDER to openai or ollama) to enable autonomous AI reasoning."
        )
        return {
            "provider": "gemini",
            "model": model,
            "is_configured": is_configured,
            "configuration_message": msg,
        }

    if provider in ("openai", "openai_compatible"):
        key = (settings.OPENAI_API_KEY or "").strip()
        is_configured = bool(key)
        msg = (
            f"Connected to {provider} ({model})."
            if is_configured
            else f"OPENAI_API_KEY is not set for provider '{provider}'. Set OPENAI_API_KEY in backend/.env."
        )
        return {
            "provider": provider,
            "model": model,
            "is_configured": is_configured,
            "configuration_message": msg,
        }

    if provider == "ollama":
        base = (settings.OLLAMA_BASE_URL or "http://localhost:11434").strip().rstrip("/")
        is_ready = False
        msg = f"Configured for Ollama at {base} with model {model}."
        if base and model:
            try:
                with httpx.Client(timeout=1.5) as client:
                    tags_resp = client.get(f"{base}/api/tags")
                if tags_resp.status_code == 200:
                    models = [
                        str(m.get("name") or "")
                        for m in (tags_resp.json().get("models") or [])
                    ]
                    if any(m == model or m.split(":")[0] == model.split(":")[0] for m in models):
                        is_ready = True
                        msg = f"Connected to Ollama at {base} — model '{model}' is loaded and ready."
                    else:
                        is_ready = False
                        msg = (
                            f"Ollama reachable at {base}, but model '{model}' is not pulled yet. "
                            f"Installed models: {', '.join(models) or 'none'}."
                        )
                else:
                    msg = f"Ollama at {base} returned HTTP {tags_resp.status_code}."
            except httpx.HTTPError:
                is_ready = False
                msg = (
                    f"Ollama daemon is unreachable at {base}. Start Ollama ('ollama serve') to use {model}."
                )
        return {
            "provider": "ollama",
            "model": model,
            "is_configured": is_ready,
            "configuration_message": msg,
        }

    return {
        "provider": provider,
        "model": model,
        "is_configured": False,
        "configuration_message": f"Unsupported LLM_PROVIDER '{provider}'. Choose gemini, openai, openai_compatible, or ollama.",
    }


def get_llm_provider(settings: Settings) -> BaseLLMProvider:
    """Instantiate the configured modular LLM provider from application settings."""
    provider = (settings.LLM_PROVIDER or "gemini").strip().lower()
    model = (settings.LLM_MODEL or "gemini-3.5-flash-lite").strip()

    if provider == "gemini":
        return GeminiProvider(
            api_key=settings.GEMINI_API_KEY or settings.GOOGLE_API_KEY,
            model=model,
            api_version=settings.GEMINI_API_VERSION,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )

    if provider in ("openai", "openai_compatible"):
        return OpenAICompatibleProvider(
            provider_name=provider,
            base_url=settings.OPENAI_BASE_URL,
            model=model,
            api_key=settings.OPENAI_API_KEY,
            require_api_key=True,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )

    if provider == "ollama":
        ollama_base = (settings.OLLAMA_BASE_URL or "http://localhost:11434").rstrip("/")
        if not ollama_base.endswith("/v1"):
            ollama_base = f"{ollama_base}/v1"
        return OpenAICompatibleProvider(
            provider_name="ollama",
            base_url=ollama_base,
            model=model,
            api_key="ollama",
            require_api_key=False,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )

    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{provider}'. Valid options are gemini, openai, openai_compatible, ollama."
    )

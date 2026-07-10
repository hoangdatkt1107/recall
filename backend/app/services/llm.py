"""LLM provider abstraction.

Ollama and Gemini both expose OpenAI-compatible /chat/completions, so one
client covers both; only base URL, API key, and model differ.
"""

import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Protocol

import httpx
from fastapi import HTTPException

from ..config import get_settings
from ..models import UserSettings
from .crypto import decrypt_secret

settings = get_settings()


class LLMProvider(Protocol):
    name: str
    model: str

    def chat_stream(self, messages: list[dict]) -> AsyncIterator[str]: ...


@dataclass
class OpenAICompatProvider:
    name: str
    base_url: str
    api_key: str
    model: str
    extra_body: dict | None = None

    async def chat_stream(self, messages: list[dict]) -> AsyncIterator[str]:
        body = {"model": self.model, "messages": messages, "stream": True}
        if self.extra_body:
            body.update(self.extra_body)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        async with httpx.AsyncClient(timeout=httpx.Timeout(300, connect=10)) as client:
            async with client.stream(
                "POST", f"{self.base_url}/chat/completions", json=body, headers=headers
            ) as resp:
                if resp.status_code >= 400:
                    detail = (await resp.aread()).decode(errors="replace")[:500]
                    raise HTTPException(
                        502, f"{self.name} provider error ({resp.status_code}): {detail}"
                    )
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        return
                    try:
                        delta = json.loads(payload)["choices"][0]["delta"]
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
                    token = delta.get("content")
                    if token:
                        yield token


def get_llm_provider(user_settings: UserSettings | None) -> OpenAICompatProvider:
    """Resolve per user from user_settings.llm_provider, falling back to env."""
    provider = (user_settings.llm_provider if user_settings else None) or settings.llm_provider

    if provider == "gemini":
        key_enc = user_settings.gemini_key_enc if user_settings else None
        key = decrypt_secret(key_enc) if key_enc else None
        # Cloud build: fall back to the server-wide key so users don't each need one.
        if not key:
            key = settings.gemini_api_key or None
        if not key:
            raise HTTPException(
                400,
                "Gemini is selected but no API key is configured. "
                "Set GEMINI_API_KEY on the server or add your own key in Settings.",
            )
        model = (user_settings.gemini_model if user_settings else None) or settings.gemini_model
        return OpenAICompatProvider(
            name="gemini",
            base_url=settings.gemini_openai_base_url,
            api_key=key,
            model=model,
        )

    model = (user_settings.ollama_model if user_settings else None) or settings.ollama_model
    return OpenAICompatProvider(
        name="ollama",
        base_url=f"{settings.ollama_base_url}/v1",
        api_key="ollama",  # Ollama ignores the key but the header must exist
        model=model,
        # Qwen3 emits <think> reasoning blocks by default; disable for chat UX
        extra_body={"chat_template_kwargs": {"enable_thinking": False}}
        if model.startswith("qwen3")
        else None,
    )

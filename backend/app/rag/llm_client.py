"""Provider-agnostic async LLM client supporting Google Gemini and OpenAI-compatible APIs."""

import json
import logging
import re
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from google import genai
from google.genai import types
from openai import AsyncOpenAI

from app.config import Settings
from app.utils.retry import DailyCostTracker, retry_async

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
logger = logging.getLogger(__name__)
_GEMINI_MODEL_RE = re.compile(r"^gemini-[a-z0-9._-]{2,60}$", re.IGNORECASE)
_request_llm_override: ContextVar[tuple[str | None, str | None]] = ContextVar(
    "request_llm_override", default=(None, None)
)


def validate_gemini_model_name(model: str | None) -> str | None:
    """Validate and normalize a user-supplied Gemini model ID."""
    if model is None:
        return None
    cleaned = model.strip()
    if not cleaned:
        return None
    if cleaned.startswith("models/"):
        cleaned = cleaned[len("models/") :]
    if not _GEMINI_MODEL_RE.match(cleaned):
        raise ValueError(f"Invalid Gemini model identifier: {cleaned}")
    return cleaned


@contextmanager
def use_request_llm_override(
    api_key: str | None, model: str | None
) -> Iterator[None]:
    """Temporarily bind a per-request BYOK Gemini API key and/or model via ContextVar."""
    clean_key = api_key.strip() if api_key else None
    clean_model = model.strip() if model else None
    token = _request_llm_override.set((clean_key or None, clean_model or None))
    try:
        yield
    finally:
        _request_llm_override.reset(token)


class LLMClient:
    """Unified async LLM wrapper for Gemini and OpenAI-compatible providers (Groq, OpenRouter)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.provider = settings.llm_provider
        self.cost_tracker = DailyCostTracker(max_cost_usd=settings.max_daily_chat_cost_usd)

        self._genai: genai.Client | None = None
        self._openai: AsyncOpenAI | None = None

        if self.provider == "openai_compat" and settings.openai_compat_api_key:
            self._openai = AsyncOpenAI(
                api_key=settings.openai_compat_api_key,
                base_url=settings.openai_compat_base_url or None,
            )
        elif settings.gemini_api_key:
            self._genai = genai.Client(api_key=settings.gemini_api_key)

    def _model_name(self, fast: bool = False) -> str:
        if self._openai is not None:
            return self.settings.openai_compat_model or "llama-3.3-70b-versatile"
        return self.settings.fast_llm_model if fast else self.settings.primary_llm_model

    def _resolve_client_and_model(
        self, fast: bool = False
    ) -> tuple[genai.Client | None, AsyncOpenAI | None, str, bool]:
        """Resolve active client & model, honoring per-request BYOK overrides."""
        override_key, override_model = _request_llm_override.get()
        if override_key:
            model = (
                self.settings.fast_llm_model
                if fast
                else (override_model or self.settings.primary_llm_model)
            )
            return genai.Client(api_key=override_key), None, model, True
        if override_model and self._genai is not None:
            model = self.settings.fast_llm_model if fast else override_model
            return self._genai, None, model, False
        return self._genai, self._openai, self._model_name(fast=fast), False

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        fast: bool = False,
        temperature: float = 0.2,
    ) -> str:
        """Generate a complete text response."""
        genai_client, openai_client, model, is_byok = self._resolve_client_and_model(fast=fast)
        if not is_byok:
            self.cost_tracker.record(0.0005)

        if openai_client is not None:
            resp = await retry_async(
                lambda: openai_client.chat.completions.create(
                    model=model,
                    temperature=temperature,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
            )
            return (resp.choices[0].message.content or "").strip()

        if genai_client is None:
            raise RuntimeError("No LLM API key configured (GEMINI_API_KEY or OPENAI_COMPAT_API_KEY).")

        resp = await retry_async(
            lambda: genai_client.aio.models.generate_content(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                ),
            )
        )
        return (resp.text or "").strip()

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        fast: bool = True,
    ) -> dict[str, Any]:
        """Generate and parse a JSON object response."""
        genai_client, openai_client, model, is_byok = self._resolve_client_and_model(fast=fast)
        if not is_byok:
            self.cost_tracker.record(0.0003)

        if openai_client is not None:
            resp = await retry_async(
                lambda: openai_client.chat.completions.create(
                    model=model,
                    temperature=0.0,
                    response_format={"type": "json_object"},
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
            )
            raw = (resp.choices[0].message.content or "{}").strip()
        elif genai_client is not None:
            async def _call_gemini(target_model: str) -> str:
                config_kwargs: dict[str, Any] = {
                    "system_instruction": system_prompt,
                    "temperature": 0.0,
                    "response_mime_type": "application/json",
                }
                thinking_cfg_cls = getattr(types, "ThinkingConfig", None)
                if thinking_cfg_cls is not None and "2.5" in target_model.lower():
                    config_kwargs["thinking_config"] = thinking_cfg_cls(thinking_budget=0)
                resp = await retry_async(
                    lambda: genai_client.aio.models.generate_content(
                        model=target_model,
                        contents=user_prompt,
                        config=types.GenerateContentConfig(**config_kwargs),
                    )
                )
                return (resp.text or "{}").strip()

            try:
                raw = await _call_gemini(model)
            except Exception as exc:
                err_msg = str(exc)
                if (
                    fast
                    and model != self.settings.primary_llm_model
                    and ("404" in err_msg or "NOT_FOUND" in err_msg)
                ):
                    logger.warning(
                        "Fast model %s returned 404/NOT_FOUND; falling back to %s",
                        model,
                        self.settings.primary_llm_model,
                    )
                    raw = await _call_gemini(self.settings.primary_llm_model)
                else:
                    raise
        else:
            raise RuntimeError("No LLM API key configured (GEMINI_API_KEY or OPENAI_COMPAT_API_KEY).")

        cleaned = _JSON_FENCE_RE.sub("", raw).strip()
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    async def stream_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        fast: bool = False,
        temperature: float = 0.2,
    ) -> AsyncIterator[str]:
        """Stream text tokens asynchronously."""
        genai_client, openai_client, model, is_byok = self._resolve_client_and_model(fast=fast)
        if not is_byok:
            self.cost_tracker.record(0.0008)

        if openai_client is not None:
            stream = await retry_async(
                lambda: openai_client.chat.completions.create(
                    model=model,
                    temperature=temperature,
                    stream=True,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
            return

        if genai_client is None:
            raise RuntimeError("No LLM API key configured (GEMINI_API_KEY or OPENAI_COMPAT_API_KEY).")

        stream = await retry_async(
            lambda: genai_client.aio.models.generate_content_stream(
                model=model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                ),
            )
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text

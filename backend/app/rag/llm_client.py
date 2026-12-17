"""Provider-agnostic async LLM client supporting Google Gemini and OpenAI-compatible APIs."""

import json
import re
from collections.abc import AsyncIterator
from typing import Any

from google import genai
from google.genai import types
from openai import AsyncOpenAI

from app.config import Settings
from app.utils.retry import DailyCostTracker, retry_async

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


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

    async def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        fast: bool = False,
        temperature: float = 0.2,
    ) -> str:
        """Generate a complete text response."""
        self.cost_tracker.record(0.0005)
        model = self._model_name(fast=fast)

        if self._openai is not None:
            resp = await retry_async(
                lambda: self._openai.chat.completions.create(  # type: ignore[union-attr]
                    model=model,
                    temperature=temperature,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
            )
            return (resp.choices[0].message.content or "").strip()

        if self._genai is None:
            raise RuntimeError("No LLM API key configured (GEMINI_API_KEY or OPENAI_COMPAT_API_KEY).")

        resp = await retry_async(
            lambda: self._genai.aio.models.generate_content(  # type: ignore[union-attr]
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
        self.cost_tracker.record(0.0003)
        model = self._model_name(fast=fast)

        if self._openai is not None:
            resp = await retry_async(
                lambda: self._openai.chat.completions.create(  # type: ignore[union-attr]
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
        elif self._genai is not None:
            resp = await retry_async(
                lambda: self._genai.aio.models.generate_content(  # type: ignore[union-attr]
                    model=model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.0,
                        response_mime_type="application/json",
                    ),
                )
            )
            raw = (resp.text or "{}").strip()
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
        self.cost_tracker.record(0.0008)
        model = self._model_name(fast=fast)

        if self._openai is not None:
            stream = await self._openai.chat.completions.create(
                model=model,
                temperature=temperature,
                stream=True,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            async for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
            return

        if self._genai is None:
            raise RuntimeError("No LLM API key configured (GEMINI_API_KEY or OPENAI_COMPAT_API_KEY).")

        async for chunk in await self._genai.aio.models.generate_content_stream(
            model=model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=temperature,
            ),
        ):
            if chunk.text:
                yield chunk.text

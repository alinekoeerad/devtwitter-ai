"""Single-call intent router, conversational rewriter, filter extractor & bilingual expander."""

import logging
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.rag.llm_client import LLMClient

logger = logging.getLogger(__name__)

_ANALYZER_SYSTEM_PROMPT = """You are a query routing and search-expansion assistant for a Persian/English software engineering archive (@DevTwitter).
Given the conversation history and the user's latest message, output a JSON object with exact keys:
- "intent": one of "retrieve", "history_only", or "chitchat".
  - Use "chitchat" ONLY for pure greetings/thanks with no technical question (e.g. "سلام", "ممنون").
  - Use "history_only" ONLY when the user asks to reformat/translate/explain code or text ALREADY present in the previous assistant message (e.g. "کدش رو به TypeScript بنویس", "خلاصه‌اش کن") without needing new archive posts.
  - Whenever uncertain (e.g. "یه مثال دیگه بده", "ابزار دیگه‌ای هم هست؟", or any technical topic), ALWAYS default to "retrieve".
- "standalone_query": self-contained rewrite of the user query resolving pronouns and implicit references from history. CRITICAL: For vague follow-ups like "یه مثال دیگه؟", "ابزار دیگه‌ای هست؟", "بیشتر بگو", or "any other alternatives?", you MUST explicitly carry over the main technical topic/entity from the most recent conversation turns (e.g., if the prior turn discussed Postman alternatives, rewrite "یه ابزار دیگه هم هست؟" as "ابزارهای جایگزین Postman برای تست API در کانال").
- "persian_query": concise Persian search query optimized for retrieval (preserving the anchored topic from standalone_query).
- "english_query": concise English technical translation/keywords for cross-lingual matching (preserving the anchored topic/entities from standalone_query).
- "year": integer year if explicitly requested (e.g. 2024), otherwise null.
- "content_types": array of requested types from ["text", "link", "photo", "pdf", "audio", "video", "poll"], or [] if unspecified."""


class QueryAnalysis(BaseModel):
    """Structured output from single-call query analysis."""

    intent: Literal["retrieve", "history_only", "chitchat"] = "retrieve"
    standalone_query: str
    persian_query: str
    english_query: str
    year: int | None = None
    years: list[int] = Field(default_factory=list)
    content_types: list[str] = Field(default_factory=list)


class QueryAnalyzer:
    """Performs single-call intent routing, query rewriting, and bilingual expansion."""

    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    async def analyze(
        self,
        query: str,
        history: list[dict[str, str]],
        explicit_year: int | None = None,
        explicit_years: list[int] | None = None,
        explicit_content_types: list[str] | None = None,
    ) -> QueryAnalysis:
        """Analyze query in one structured LLM call, respecting explicit UI filters."""
        history_lines = [
            f"{m['role'].upper()}: {m['content'][:900]}"
            for m in history[-6:]
        ]
        history_block = "\n".join(history_lines) if history_lines else "(no prior turns)"
        user_prompt = f"Conversation history:\n{history_block}\n\nLatest user message:\n{query}"

        raw: dict[str, Any] = {}
        try:
            raw = await self.llm.generate_json(_ANALYZER_SYSTEM_PROMPT, user_prompt, fast=True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("QueryAnalyzer.analyze fallback due to %s: %s", type(exc).__name__, exc)
            raw = {}

        intent = raw.get("intent", "retrieve")
        if intent not in {"retrieve", "history_only", "chitchat"}:
            intent = "retrieve"

        standalone = str(raw.get("standalone_query") or query).strip() or query
        persian_q = str(raw.get("persian_query") or standalone).strip() or standalone
        english_q = str(raw.get("english_query") or standalone).strip() or standalone

        parsed_year = raw.get("year")
        if explicit_years:
            years_val = sorted({int(y) for y in explicit_years})
        elif explicit_year is not None:
            years_val = [int(explicit_year)]
        elif isinstance(parsed_year, int):
            years_val = [int(parsed_year)]
        else:
            years_val = []
        year_val = years_val[0] if len(years_val) == 1 else None

        raw_types = raw.get("content_types") or []
        valid_types = [t for t in raw_types if isinstance(t, str)] if isinstance(raw_types, list) else []
        ctypes = explicit_content_types if explicit_content_types else valid_types

        return QueryAnalysis(
            intent=intent,
            standalone_query=standalone,
            persian_query=persian_q,
            english_query=english_q,
            year=year_val,
            years=years_val,
            content_types=ctypes,
        )

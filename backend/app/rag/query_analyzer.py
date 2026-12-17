"""Single-call intent router, conversational rewriter, filter extractor & bilingual expander."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.rag.llm_client import LLMClient

_ANALYZER_SYSTEM_PROMPT = """You are a query routing and search-expansion assistant for a Persian/English software engineering archive (@DevTwitter).
Given the conversation history and the user's latest message, output a JSON object with exact keys:
- "intent": one of "retrieve", "history_only", or "chitchat".
  - Use "chitchat" ONLY for pure greetings/thanks with no technical question (e.g. "سلام", "ممنون").
  - Use "history_only" ONLY when the user asks to reformat/translate/explain code or text ALREADY present in the previous assistant message (e.g. "کدش رو به TypeScript بنویس", "خلاصه‌اش کن") without needing new archive posts.
  - Whenever uncertain (e.g. "یه مثال دیگه بده", "ابزار دیگه‌ای هم هست؟", or any technical topic), ALWAYS default to "retrieve".
- "standalone_query": self-contained rewrite of the user query resolving pronouns from history.
- "persian_query": concise Persian search query optimized for retrieval.
- "english_query": concise English technical translation/keywords for cross-lingual matching.
- "year": integer year if explicitly requested (e.g. 2024), otherwise null.
- "content_types": array of requested types from ["text", "link", "photo", "pdf", "audio", "video", "poll"], or [] if unspecified."""


class QueryAnalysis(BaseModel):
    """Structured output from single-call query analysis."""

    intent: Literal["retrieve", "history_only", "chitchat"] = "retrieve"
    standalone_query: str
    persian_query: str
    english_query: str
    year: int | None = None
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
        explicit_content_types: list[str] | None = None,
    ) -> QueryAnalysis:
        """Analyze query in one structured LLM call, respecting explicit UI filters."""
        history_lines = [
            f"{m['role'].upper()}: {m['content'][:500]}"
            for m in history[-6:]
        ]
        history_block = "\n".join(history_lines) if history_lines else "(no prior turns)"
        user_prompt = f"Conversation history:\n{history_block}\n\nLatest user message:\n{query}"

        raw: dict[str, Any] = {}
        try:
            raw = await self.llm.generate_json(_ANALYZER_SYSTEM_PROMPT, user_prompt, fast=True)
        except Exception:  # noqa: BLE001
            raw = {}

        intent = raw.get("intent", "retrieve")
        if intent not in {"retrieve", "history_only", "chitchat"}:
            intent = "retrieve"

        standalone = str(raw.get("standalone_query") or query).strip() or query
        persian_q = str(raw.get("persian_query") or standalone).strip() or standalone
        english_q = str(raw.get("english_query") or standalone).strip() or standalone

        parsed_year = raw.get("year")
        year_val = explicit_year if explicit_year is not None else (int(parsed_year) if isinstance(parsed_year, int) else None)

        raw_types = raw.get("content_types") or []
        valid_types = [t for t in raw_types if isinstance(t, str)] if isinstance(raw_types, list) else []
        ctypes = explicit_content_types if explicit_content_types else valid_types

        return QueryAnalysis(
            intent=intent,
            standalone_query=standalone,
            persian_query=persian_q,
            english_query=english_q,
            year=year_val,
            content_types=ctypes,
        )

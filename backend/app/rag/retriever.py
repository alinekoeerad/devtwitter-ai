"""Hybrid RRF retriever with pinned rerankers, Abstention Gate before log1p boost, and deduplication."""

import asyncio
import math
from typing import Any

import httpx
from pydantic import BaseModel, Field
from qdrant_client import models

from app.config import Settings
from app.db.qdrant import BM25Encoder, LocalDenseEncoder, QdrantStore
from app.rag.llm_client import LLMClient
from app.rag.query_analyzer import QueryAnalysis
from app.utils.persian import normalize_persian_bm25


class RetrievedChunk(BaseModel):
    """A retrieved & scored chunk ready for grounded answer generation."""

    message_id: int
    year: int
    date_iso: str
    telegram_url: str
    content_types: list[str] = Field(default_factory=list)
    external_urls: list[str] = Field(default_factory=list)
    source_url: str | None = None
    reaction_score: int = 0
    rerank_score: float = 0.0
    final_score: float = 0.0
    text: str = ""


class RetrievalResult(BaseModel):
    """Output of HybridRetriever including abstention state."""

    chunks: list[RetrievedChunk] = Field(default_factory=list)
    abstained: bool = False
    top_rerank_score: float = 0.0
    reranker_used: str = "none"


class HybridRetriever:
    """Runs local E5 query_embed + normalized BM25 RRF, reranks, gates abstention, then boosts."""

    def __init__(
        self,
        settings: Settings,
        qdrant: QdrantStore,
        dense_encoder: LocalDenseEncoder,
        bm25: BM25Encoder,
        llm: LLMClient,
    ) -> None:
        self.settings = settings
        self.qdrant = qdrant
        self.dense_encoder = dense_encoder
        self.bm25 = bm25
        self.llm = llm

    async def retrieve(self, analysis: QueryAnalysis, top_k: int = 7) -> RetrievalResult:
        """Execute hybrid retrieval, reranking, abstention gate, reaction boost, and dedup."""
        queries_dense = [analysis.persian_query]
        if analysis.english_query and analysis.english_query.lower() != analysis.persian_query.lower():
            queries_dense.append(analysis.english_query)

        bm25_input = normalize_persian_bm25(analysis.persian_query)
        dense_vecs, sparse_vecs = await asyncio.gather(
            asyncio.to_thread(self.dense_encoder.encode_queries, queries_dense),
            asyncio.to_thread(self.bm25.encode_batch, [bm25_input]),
        )
        sparse_vec = sparse_vecs[0]

        effective_years = analysis.years or ([analysis.year] if analysis.year is not None else [])
        query_filter = self._build_filter(effective_years, analysis.content_types)

        prefetch = [
            models.Prefetch(query=dv, using="dense", limit=25, filter=query_filter)
            for dv in dense_vecs
        ]
        prefetch.append(models.Prefetch(query=sparse_vec, using="bm25", limit=25, filter=query_filter))

        response = await self.qdrant.client.query_points(
            collection_name=self.qdrant.collection_name,
            prefetch=prefetch,
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=25,
            with_payload=True,
        )

        candidates: list[RetrievedChunk] = []
        for pt in response.points:
            p = pt.payload or {}
            candidates.append(
                RetrievedChunk(
                    message_id=int(p.get("message_id", 0)),
                    year=int(p.get("year", 0)),
                    date_iso=str(p.get("date_iso", "")),
                    telegram_url=str(p.get("telegram_url", "")),
                    content_types=list(p.get("content_types") or []),
                    external_urls=list(p.get("external_urls") or []),
                    source_url=p.get("source_url"),
                    reaction_score=int(p.get("reaction_score", 0)),
                    rerank_score=float(pt.score),
                    final_score=float(pt.score),
                    text=str(p.get("text", "")),
                )
            )

        if not candidates:
            return RetrievalResult(chunks=[], abstained=True, top_rerank_score=0.0, reranker_used="none")

        # Rerank and execute Abstention Gate BEFORE applying reaction_score boost
        reranked, reranker_used, passes_gate, top_score = await self._rerank_and_gate(
            analysis.standalone_query, candidates
        )
        if not passes_gate:
            return RetrievalResult(
                chunks=[],
                abstained=True,
                top_rerank_score=top_score,
                reranker_used=reranker_used,
            )

        # Apply log1p reaction_score tie-breaker AFTER abstention gate passes
        weight = self.settings.reaction_boost_weight
        for ch in reranked:
            boost = weight * math.log1p(max(ch.reaction_score, 0)) / 5.0
            ch.final_score = ch.rerank_score + boost

        reranked.sort(key=lambda c: c.final_score, reverse=True)

        # Deduplicate max 2 chunks per message_id
        selected: list[RetrievedChunk] = []
        per_post_counts: dict[int, int] = {}
        for ch in reranked:
            cnt = per_post_counts.get(ch.message_id, 0)
            if cnt >= 2:
                continue
            per_post_counts[ch.message_id] = cnt + 1
            selected.append(ch)
            if len(selected) >= top_k:
                break

        return RetrievalResult(
            chunks=selected,
            abstained=False,
            top_rerank_score=top_score,
            reranker_used=reranker_used,
        )

    @staticmethod
    def _build_filter(years: list[int], content_types: list[str]) -> models.Filter | None:
        must: list[models.Condition] = []
        if len(years) == 1:
            must.append(models.FieldCondition(key="year", match=models.MatchValue(value=years[0])))
        elif len(years) > 1:
            must.append(models.FieldCondition(key="year", match=models.MatchAny(any=years)))
        if content_types:
            must.append(models.FieldCondition(key="content_types", match=models.MatchAny(any=content_types)))
        return models.Filter(must=must) if must else None

    async def _rerank_and_gate(
        self, query: str, candidates: list[RetrievedChunk]
    ) -> tuple[list[RetrievedChunk], str, bool, float]:
        docs = [c.text[:2500] for c in candidates]

        if self.settings.jina_api_key:
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.post(
                        "https://api.jina.ai/v1/rerank",
                        headers={"Authorization": f"Bearer {self.settings.jina_api_key}"},
                        json={
                            "model": self.settings.jina_reranker_model,
                            "query": query,
                            "documents": docs,
                            "top_n": len(docs),
                        },
                    )
                    resp.raise_for_status()
                    results = resp.json().get("results", [])
                    ordered: list[RetrievedChunk] = []
                    for r in results:
                        ch = candidates[r["index"]].model_copy()
                        ch.rerank_score = float(r["relevance_score"])
                        ordered.append(ch)
                    top_score = ordered[0].rerank_score if ordered else 0.0
                    return ordered, "jina", top_score >= self.settings.jina_min_score, top_score
            except Exception:  # noqa: BLE001
                pass

        if self.settings.cohere_api_key:
            try:
                async with httpx.AsyncClient(timeout=15.0) as client:
                    resp = await client.post(
                        "https://api.cohere.com/v2/rerank",
                        headers={"Authorization": f"Bearer {self.settings.cohere_api_key}"},
                        json={
                            "model": self.settings.cohere_reranker_model,
                            "query": query,
                            "documents": docs,
                            "top_n": len(docs),
                        },
                    )
                    resp.raise_for_status()
                    results = resp.json().get("results", [])
                    ordered = []
                    for r in results:
                        ch = candidates[r["index"]].model_copy()
                        ch.rerank_score = float(r["relevance_score"])
                        ordered.append(ch)
                    top_score = ordered[0].rerank_score if ordered else 0.0
                    return ordered, "cohere", top_score >= self.settings.cohere_min_score, top_score
            except Exception:  # noqa: BLE001
                pass

        # LLM listwise fallback with binary sufficiency check (can_answer: bool)
        snippets = "\n".join(
            f"[{idx}] Post #{c.message_id} ({c.date_iso[:10]}): {c.text[:400]}"
            for idx, c in enumerate(candidates[:15])
        )
        sys_prompt = (
            "You are a strict relevance judge. Given a query and candidate archive snippets, return JSON with:\n"
            '- "can_answer": boolean (true ONLY if at least one snippet contains relevant facts to answer the query; false if off-topic).\n'
            '- "ranked_indices": list of integer indices ordered from most relevant to least relevant.'
        )
        user_prompt = f"Query: {query}\n\nCandidates:\n{snippets}"
        try:
            res: dict[str, Any] = await self.llm.generate_json(sys_prompt, user_prompt, fast=True)
            can_answer = bool(res.get("can_answer", True))
            indices = [i for i in (res.get("ranked_indices") or []) if isinstance(i, int) and 0 <= i < len(candidates)]
            seen = set(indices)
            ordered = [candidates[i] for i in indices] + [c for idx, c in enumerate(candidates) if idx not in seen]
            for rank_idx, ch in enumerate(ordered):
                ch.rerank_score = round(1.0 / (rank_idx + 1), 4)
            return ordered, "llm_binary", can_answer, (1.0 if can_answer else 0.0)
        except Exception:  # noqa: BLE001
            # Fallback to RRF order if LLM judge is unavailable
            top_score = candidates[0].rerank_score if candidates else 0.0
            return candidates, "rrf_fallback", bool(candidates), top_score

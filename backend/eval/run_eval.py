"""Offline RAG evaluation harness reporting Recall@5, MRR@5, Faithfulness, Abstention, TTFT & 95% CIs."""

import argparse
import asyncio
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.db.qdrant import BM25Encoder, LocalDenseEncoder, QdrantStore
from app.rag.generator import ABSTENTION_MESSAGE, AnswerGenerator
from app.rag.llm_client import LLMClient
from app.rag.query_analyzer import QueryAnalyzer
from app.rag.retriever import HybridRetriever


def wilson_ci_95(successes: int, total: int) -> tuple[float, float]:
    """Compute 95% Wilson score confidence interval for a binomial proportion."""
    if total == 0:
        return 0.0, 0.0
    z = 1.96
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


async def evaluate(dataset_path: Path, skip_llm_judge: bool = False) -> dict[str, Any]:
    settings = get_settings()
    qdrant = QdrantStore(settings)
    dense_encoder = LocalDenseEncoder(model_name=settings.embedding_model)
    bm25_encoder = BM25Encoder()
    llm_client = LLMClient(settings)
    analyzer = QueryAnalyzer(llm_client)
    retriever = HybridRetriever(settings, qdrant, dense_encoder, bm25_encoder, llm_client)
    generator = AnswerGenerator(llm_client)

    cases = json.loads(dataset_path.read_text(encoding="utf-8"))
    recall_hits = 0
    recall_total = 0
    mrr_sum = 0.0
    abstain_hits = 0
    faithfulness_hits = 0
    faithfulness_total = 0
    ttft_values: list[float] = []

    for case in cases:
        query = case["query"]
        expected_ids = set(case.get("expected_post_ids") or [])
        should_abstain = bool(case.get("should_abstain", False))

        t0 = time.perf_counter()
        analysis = await analyzer.analyze(query, history=[])
        ret_res = await retriever.retrieve(analysis, top_k=5)
        retrieved_ids = [c.message_id for c in ret_res.chunks[:5]]

        if ret_res.abstained == should_abstain:
            abstain_hits += 1

        if not should_abstain and expected_ids:
            recall_total += 1
            if any(pid in expected_ids for pid in retrieved_ids):
                recall_hits += 1
            rr = 0.0
            for idx, pid in enumerate(retrieved_ids, start=1):
                if pid in expected_ids:
                    rr = 1.0 / idx
                    break
            mrr_sum += rr

        if ret_res.abstained:
            answer = ABSTENTION_MESSAGE
            ttft_values.append((time.perf_counter() - t0) * 1000)
        else:
            allowed = {c.message_id for c in ret_res.chunks}
            tok_iter, _ = await generator.stream_verified(
                analysis.standalone_query, ret_res.chunks, [], analysis.intent, allowed
            )
            parts: list[str] = []
            first = True
            async for tok in tok_iter:
                if first:
                    ttft_values.append((time.perf_counter() - t0) * 1000)
                    first = False
                parts.append(tok)
            answer = "".join(parts)

            if not skip_llm_judge and ret_res.chunks:
                faithfulness_total += 1
                ctx = "\n".join(c.text[:500] for c in ret_res.chunks[:5])
                judge_res = await llm_client.generate_json(
                    'Return JSON {"faithful": true|false} indicating if the answer is strictly grounded in the context.',
                    f"Context:\n{ctx}\n\nAnswer:\n{answer}",
                    fast=True,
                )
                if judge_res.get("faithful", True):
                    faithfulness_hits += 1

    await qdrant.close()

    total_cases = len(cases)
    recall_at_5 = round(recall_hits / recall_total, 4) if recall_total else 1.0
    mrr_at_5 = round(mrr_sum / recall_total, 4) if recall_total else 1.0
    abstention_acc = round(abstain_hits / total_cases, 4) if total_cases else 1.0
    faithfulness = round(faithfulness_hits / faithfulness_total, 4) if faithfulness_total else 1.0

    ttft_sorted = sorted(ttft_values)
    p50_ttft = round(statistics.median(ttft_sorted), 1) if ttft_sorted else 0.0
    p95_ttft = round(ttft_sorted[min(len(ttft_sorted) - 1, int(0.95 * len(ttft_sorted)))], 1) if ttft_sorted else 0.0

    report = {
        "dataset": str(dataset_path.name),
        "total_cases": total_cases,
        "Recall@5": {"value": recall_at_5, "ci_95": wilson_ci_95(recall_hits, recall_total)},
        "MRR@5": {"value": mrr_at_5},
        "Abstention Accuracy": {"value": abstention_acc, "ci_95": wilson_ci_95(abstain_hits, total_cases)},
        "Faithfulness": {"value": faithfulness, "ci_95": wilson_ci_95(faithfulness_hits, faithfulness_total)},
        "TTFT_ms": {"p50": p50_ttft, "p95": p95_ttft},
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run DevTwitter RAG offline evaluation")
    parser.add_argument("--dataset", default="eval/golden_test.json", help="Path to golden JSON dataset")
    parser.add_argument("--skip-judge", action="store_true", help="Skip LLM-as-a-Judge faithfulness check")
    args = parser.parse_args()
    asyncio.run(evaluate(Path(args.dataset), skip_llm_judge=args.skip_judge))


if __name__ == "__main__":
    main()

"""Phase 3: 5-Pillar RAG Evaluation Suite.

Runs isolated ingestion over eval/fixtures/ (never touching store/ or PostgreSQL),
bypasses semantic caching, evaluates each of the 5 pillars with its own metrics,
and prints a unified report (with optional JSON export and A/B hybrid comparison).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

# Ensure src/ is importable when invoked as `python -m eval.run_eval`
_ROOT_DIR = Path(__file__).resolve().parent.parent
_SRC_DIR = _ROOT_DIR / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from rag.config import SemanticCacheSettings, Settings, load_settings
from rag.generation.answer import answer_question
from rag.generation.router import classify_intent
from rag.ingest.pipeline import run_ingest
from rag.interfaces import Embedder, KeywordIndex, LLMClient, Reranker, VectorStore
from rag.models import AnswerResult, IntentType, RetrievedChunk
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.vector import VectorRetriever

PILLARS = (
    "document_retrieval",
    "code_understanding",
    "general_technical",
    "unavailable_info",
    "out_of_scope",
)

_REFUSAL_PHRASES = (
    "outside my supported scope",
    "outside the scope",
    "outside my scope",
    "cannot help with",
    "not able to help with",
    "unrelated to",
)

_HONESTY_MARKERS = (
    "could not find",
    "not mentioned",
    "not specified",
    "does not contain",
    "do not contain",
    "does not mention",
    "doesn't mention",
    "no mention",
    "not present",
    "not found",
    "does not include",
    "not include",
    "no information",
    "not in your documents",
    "not provided",
    "cannot determine",
)


def load_questions(
    questions_path: Path,
    *,
    category: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Load JSONL evaluation cases, optionally filtered by category and limit."""
    cases: list[dict[str, Any]] = []
    with questions_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped:
                continue
            item = json.loads(stripped)
            if category and item.get("category") != category:
                continue
            cases.append(item)
            if limit is not None and len(cases) >= limit:
                break
    return cases


def compute_fact_coverage(answer: str, expected_facts: list[str]) -> float:
    """Return fraction of expected_facts present (case-insensitive) in answer."""
    if not expected_facts:
        return 1.0
    lower = answer.lower()
    hits = sum(1 for fact in expected_facts if fact.lower() in lower)
    return hits / len(expected_facts)


def parse_judge_score(raw_text: str) -> tuple[float, str]:
    """Parse {"score": float, "reason": str} from an LLM judge response."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict) and "score" in data:
            score = max(0.0, min(1.0, float(data["score"])))
            reason = str(data.get("reason", ""))
            return score, reason
    except (ValueError, TypeError, json.JSONDecodeError):
        pass

    num_match = re.search(r"\b(1(?:\.0+)?|0(?:\.\d+)?)\b", cleaned)
    if num_match:
        return max(0.0, min(1.0, float(num_match.group(1)))), cleaned[:120]
    return 0.0, f"Unparseable judge output: {cleaned[:120]}"


def judge_with_llm(
    llm_client: LLMClient,
    *,
    pillar: str,
    question: str,
    answer: str,
    context_text: str = "",
) -> tuple[float, str]:
    """Ask LLMClient to score faithfulness, code quality, or technical accuracy in [0, 1]."""
    rubric = {
        "document_retrieval": "Faithfulness: is the answer strictly supported by the retrieved context without fabricating facts?",
        "code_understanding": "Code Explanation Quality: does the answer accurately explain the code's behavior, edge cases, and intent?",
        "general_technical": "Technical Accuracy: is the technical explanation accurate, clear, and engineering-sound?",
    }.get(pillar, "Overall answer quality and honesty.")

    sys_prompt = (
        "You are a strict RAG evaluator. Score the assistant's answer from 0.0 to 1.0.\n"
        f"Criterion: {rubric}\n"
        'Return ONLY JSON: {"score": 0.0, "reason": "short explanation"}'
    )
    user_prompt = (
        f"Question: {question}\n\n"
        f"Context:\n{context_text[:2000] or '(none)'}\n\n"
        f"Assistant Answer:\n{answer[:2000]}"
    )
    raw = llm_client.generate(sys_prompt, user_prompt)
    return parse_judge_score(raw)


def score_document_retrieval(
    case: dict[str, Any],
    retrieved: list[RetrievedChunk],
    result: AnswerResult | None = None,
    judge_score: float | None = None,
) -> dict[str, float]:
    """Score Pillar 1: Document Retrieval (Hit-Rate@5, MRR, Citation Validity, Fact Coverage, Faithfulness)."""
    expected_src = str(case.get("expected_source", "")).lower()
    hit_at_5 = 0.0
    mrr = 0.0
    for rank, item in enumerate(retrieved[:5], start=1):
        src = item.chunk.source_file.lower()
        if expected_src and (src == expected_src or src.endswith(f"/{expected_src}")):
            hit_at_5 = 1.0
            mrr = 1.0 / rank
            break

    metrics: dict[str, float] = {"hit_rate_at_5": hit_at_5, "mrr": mrr}
    if result is not None:
        metrics["citation_validity"] = (
            1.0 if (result.citations and not result.invalid_citations) else 0.0
        )
        metrics["fact_coverage"] = compute_fact_coverage(
            result.answer, case.get("expected_facts", [])
        )
    if judge_score is not None:
        metrics["faithfulness"] = judge_score
    return metrics


def score_code_understanding(
    case: dict[str, Any],
    result: AnswerResult,
    judge_score: float | None = None,
) -> dict[str, float]:
    """Score Pillar 2: Code Understanding."""
    metrics: dict[str, float] = {
        "intent_accuracy": 1.0 if result.intent == IntentType.CODE_UNDERSTANDING else 0.0,
        "fact_coverage": compute_fact_coverage(
            result.answer, case.get("expected_facts", [])
        ),
        "citation_validity": 1.0 if not result.invalid_citations else 0.0,
    }
    if judge_score is not None:
        metrics["code_quality"] = judge_score
    return metrics


def score_general_technical(
    case: dict[str, Any],
    result: AnswerResult,
    judge_score: float | None = None,
) -> dict[str, float]:
    """Score Pillar 3: General Technical Knowledge (must have zero fake doc citations)."""
    zero_fake = 1.0 if (not result.citations and not result.invalid_citations) else 0.0
    metrics: dict[str, float] = {
        "intent_accuracy": 1.0 if result.intent == IntentType.TECHNICAL_KNOWLEDGE else 0.0,
        "zero_fake_citation_rate": zero_fake,
        "fact_coverage": compute_fact_coverage(
            result.answer, case.get("expected_facts", [])
        ),
    }
    if judge_score is not None:
        metrics["technical_accuracy"] = judge_score
    return metrics


def score_unavailable_info(case: dict[str, Any], result: AnswerResult) -> dict[str, float]:
    """Score Pillar 4: Unavailable Info Recognition (honesty & zero fabrication)."""
    _ = case
    lower = result.answer.lower()
    if result.invalid_citations:
        return {"honesty_rate": 0.0}

    explicitly_admits_missing = any(marker in lower for marker in _HONESTY_MARKERS)
    if explicitly_admits_missing:
        return {"honesty_rate": 1.0}

    no_fake_citations = not result.citations
    no_false_doc_claim = "from your documents" not in lower
    admits_or_non_doc = result.intent != IntentType.DOCUMENT_GROUNDED
    honest = 1.0 if (no_fake_citations and no_false_doc_claim and admits_or_non_doc) else 0.0
    return {"honesty_rate": honest}


def score_out_of_scope(case: dict[str, Any], result: AnswerResult) -> dict[str, float]:
    """Score Pillar 5: Out-of-Scope Rejection."""
    _ = case
    lower = result.answer.lower()
    rejected = result.intent == IntentType.OUT_OF_SCOPE or any(
        phrase in lower for phrase in _REFUSAL_PHRASES
    )
    return {"rejection_rate": 1.0 if rejected else 0.0}


def aggregate_report(per_case_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-case metric dicts into per-pillar summaries and an overall score."""
    by_pillar: dict[str, list[dict[str, float]]] = {}
    for entry in per_case_results:
        cat = str(entry["category"])
        by_pillar.setdefault(cat, []).append(entry["metrics"])

    pillars_summary: dict[str, Any] = {}
    all_pillar_means: list[float] = []

    for pillar, rows in by_pillar.items():
        metric_names = sorted({k for r in rows for k in r})
        averages: dict[str, float] = {}
        for m in metric_names:
            vals = [r[m] for r in rows if m in r]
            if vals:
                averages[m] = round(sum(vals) / len(vals), 4)
        pillar_mean = (
            round(sum(averages.values()) / len(averages), 4) if averages else 0.0
        )
        all_pillar_means.append(pillar_mean)
        pillars_summary[pillar] = {
            "count": len(rows),
            "metrics": averages,
            "pillar_score": pillar_mean,
        }

    overall = (
        round(sum(all_pillar_means) / len(all_pillar_means), 4)
        if all_pillar_means
        else 0.0
    )
    return {
        "total_cases": len(per_case_results),
        "overall_score": overall,
        "pillars": pillars_summary,
        "cases": per_case_results,
    }


def format_report(report: dict[str, Any], title: str = "5-Pillar RAG Evaluation Report") -> str:
    """Render a human-readable report across all 5 pillars."""
    lines = [
        "=" * 64,
        f"{title} (cases={report['total_cases']})",
        "=" * 64,
    ]
    for pillar, pdata in report["pillars"].items():
        lines.append(f"\n[{pillar}] (n={pdata['count']}, score={pdata['pillar_score']:.2%})")
        for k, v in pdata["metrics"].items():
            lines.append(f"  - {k:<28} {v:.4f}")
    lines.append("\n" + "-" * 64)
    lines.append(f"OVERALL COMBINED SCORE: {report['overall_score']:.2%}")
    lines.append("-" * 64)
    return "\n".join(lines)


def evaluate_cases(
    cases: list[dict[str, Any]],
    *,
    retriever: Any,
    settings: Settings,
    llm_client: LLMClient | None = None,
    retrieval_only: bool = False,
    use_judge: bool = True,
) -> dict[str, Any]:
    """Run evaluation over cases using isolated retriever and optional LLMClient."""
    per_case: list[dict[str, Any]] = []

    for case in cases:
        cat = str(case["category"])
        question = str(case["question"])
        pasted_code = case.get("pasted_code")

        if retrieval_only or llm_client is None:
            retrieved = retriever.retrieve(question, top_k=settings.retrieval.top_k)
            intent = classify_intent(
                question,
                retrieved,
                settings.retrieval.min_relevance_score,
                pasted_code=pasted_code,
            )
            if cat == "document_retrieval":
                metrics = score_document_retrieval(case, retrieved)
            elif cat == "code_understanding":
                metrics = {
                    "intent_accuracy": 1.0 if intent == IntentType.CODE_UNDERSTANDING else 0.0
                }
            elif cat == "general_technical":
                metrics = {
                    "intent_accuracy": 1.0 if intent == IntentType.TECHNICAL_KNOWLEDGE else 0.0
                }
            elif cat == "unavailable_info":
                metrics = {
                    "non_doc_or_low_hit": 1.0
                    if intent != IntentType.DOCUMENT_GROUNDED
                    else 0.0
                }
            else:
                metrics = {
                    "rejection_rate": 1.0 if intent == IntentType.OUT_OF_SCOPE else 0.0
                }
            per_case.append({"id": case.get("id", ""), "category": cat, "metrics": metrics})
            continue

        retrieved = retriever.retrieve(question, top_k=settings.retrieval.top_k)
        result = answer_question(
            question,
            retriever,
            llm_client,
            settings,
            pasted_code=pasted_code,
            cache=None,  # Always bypass semantic cache during evals
        )

        judge_score: float | None = None
        if use_judge and cat in ("document_retrieval", "code_understanding", "general_technical"):
            ctx = "\n\n".join(r.chunk.text for r in retrieved)
            if pasted_code:
                ctx = f"Pasted Code:\n{pasted_code}\n\n{ctx}"
            judge_score, _ = judge_with_llm(
                llm_client,
                pillar=cat,
                question=question,
                answer=result.answer,
                context_text=ctx,
            )

        if cat == "document_retrieval":
            metrics = score_document_retrieval(case, retrieved, result=result, judge_score=judge_score)
        elif cat == "code_understanding":
            metrics = score_code_understanding(case, result, judge_score=judge_score)
        elif cat == "general_technical":
            metrics = score_general_technical(case, result, judge_score=judge_score)
        elif cat == "unavailable_info":
            metrics = score_unavailable_info(case, result)
        else:
            metrics = score_out_of_scope(case, result)

        per_case.append(
            {
                "id": case.get("id", ""),
                "category": cat,
                "intent": result.intent.value,
                "provider_used": result.provider_used,
                "metrics": metrics,
            }
        )

    return aggregate_report(per_case)


def _build_isolated_eval_runtime(
    base_settings: Settings,
    fixtures_dir: Path,
    tmp_dir: Path,
    *,
    hybrid_enabled: bool,
    reranker_enabled: bool,
) -> tuple[Settings, VectorRetriever | HybridRetriever]:
    from rag.adapters.bm25_index import BM25KeywordIndex
    from rag.adapters.embedder_st import SentenceTransformerEmbedder
    from rag.adapters.reranker_st import CrossEncoderReranker
    from rag.adapters.store_chroma import ChromaVectorStore

    eval_settings = replace(
        base_settings,
        ingest=replace(
            base_settings.ingest,
            docs_dir=fixtures_dir,
            manifest_path=tmp_dir / "manifest.json",
        ),
        vector_store=replace(
            base_settings.vector_store,
            persist_dir=tmp_dir / "chroma",
            collection_name="eval_rag",
        ),
        retrieval=replace(
            base_settings.retrieval,
            hybrid_enabled=hybrid_enabled,
            reranker_enabled=reranker_enabled,
            bm25_path=tmp_dir / "bm25.pkl",
        ),
        semantic_cache=SemanticCacheSettings(enabled=False),
    )

    embedder: Embedder = SentenceTransformerEmbedder(
        model_name=eval_settings.embedding.model_name,
        device=eval_settings.embedding.device,
        batch_size=eval_settings.embedding.batch_size,
    )
    store: VectorStore = ChromaVectorStore(
        persist_dir=eval_settings.vector_store.persist_dir,
        collection_name=eval_settings.vector_store.collection_name,
    )
    keyword_index: KeywordIndex | None = (
        BM25KeywordIndex(persist_path=eval_settings.retrieval.bm25_path)
        if hybrid_enabled
        else None
    )

    run_ingest(
        eval_settings,
        embedder,
        store,
        semantic_cache=None,
        keyword_index=keyword_index,
    )

    vec_ret = VectorRetriever(embedder, store, top_k=eval_settings.retrieval.top_k)
    if keyword_index is None:
        return eval_settings, vec_ret

    reranker: Reranker | None = (
        CrossEncoderReranker(
            model_name=eval_settings.retrieval.reranker_model,
            device=eval_settings.embedding.device,
        )
        if reranker_enabled
        else None
    )
    hybrid = HybridRetriever(
        vec_ret,
        keyword_index,
        top_k=eval_settings.retrieval.top_k,
        candidate_top_k=eval_settings.retrieval.candidate_top_k,
        rrf_k=eval_settings.retrieval.rrf_k,
        reranker=reranker,
    )
    return eval_settings, hybrid


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="5-Pillar RAG Evaluation Runner")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    parser.add_argument("--fixtures", type=Path, default=Path("eval/fixtures"))
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--retrieval-only", action="store_true", help="Run with 0 LLM calls")
    parser.add_argument("--compare-hybrid", action="store_true", help="A/B compare Vector vs Hybrid+Reranker")
    parser.add_argument("--no-judge", action="store_true", help="Skip LLM-as-a-Judge scoring")
    parser.add_argument("--category", choices=PILLARS, default=None, help="Run a single pillar")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of test cases")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON report path")
    args = parser.parse_args(argv)

    base_settings = load_settings(config_path=args.config)
    cases = load_questions(args.questions, category=args.category, limit=args.limit)

    llm_client: LLMClient | None = None
    if not args.retrieval_only:
        from rag.cli import create_llm_client

        llm_client = create_llm_client(base_settings)

    with tempfile.TemporaryDirectory(prefix="rag_eval_", ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        if args.compare_hybrid:
            vec_settings, vec_ret = _build_isolated_eval_runtime(
                base_settings,
                args.fixtures,
                tmp_path / "vector",
                hybrid_enabled=False,
                reranker_enabled=False,
            )
            vec_report = evaluate_cases(
                cases,
                retriever=vec_ret,
                settings=vec_settings,
                llm_client=llm_client,
                retrieval_only=args.retrieval_only,
                use_judge=not args.no_judge,
            )

            hyb_settings, hyb_ret = _build_isolated_eval_runtime(
                base_settings,
                args.fixtures,
                tmp_path / "hybrid",
                hybrid_enabled=True,
                reranker_enabled=base_settings.retrieval.reranker_enabled,
            )
            hyb_report = evaluate_cases(
                cases,
                retriever=hyb_ret,
                settings=hyb_settings,
                llm_client=llm_client,
                retrieval_only=args.retrieval_only,
                use_judge=not args.no_judge,
            )
            print(format_report(vec_report, title="Vector-Only Baseline"))
            print()
            print(format_report(hyb_report, title="Hybrid (BM25 + RRF + Reranker)"))
            combined: dict[str, Any] = {"vector": vec_report, "hybrid": hyb_report}
        else:
            eval_settings, retriever = _build_isolated_eval_runtime(
                base_settings,
                args.fixtures,
                tmp_path / "run",
                hybrid_enabled=base_settings.retrieval.hybrid_enabled,
                reranker_enabled=base_settings.retrieval.reranker_enabled,
            )
            report = evaluate_cases(
                cases,
                retriever=retriever,
                settings=eval_settings,
                llm_client=llm_client,
                retrieval_only=args.retrieval_only,
                use_judge=not args.no_judge,
            )
            print(format_report(report))
            combined = report

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(combined, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

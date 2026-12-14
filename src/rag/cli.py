"""CLI entrypoint for ingesting documents and asking questions."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running directly as `python -m src.rag.cli` from repository root
_SRC_DIR = Path(__file__).resolve().parent.parent
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from rag.adapters.bm25_index import BM25KeywordIndex
from rag.adapters.cache_chroma import ChromaSemanticCache
from rag.adapters.embedder_st import SentenceTransformerEmbedder
from rag.adapters.llm_gemini import GeminiLLMClient
from rag.adapters.llm_groq import GroqLLMClient
from rag.adapters.llm_ollama import OllamaLLMClient
from rag.adapters.reranker_st import CrossEncoderReranker
from rag.adapters.storage_s3 import LocalFileStorage, S3FileStorage
from rag.adapters.store_chroma import ChromaVectorStore
from rag.config import Settings, load_settings
from rag.generation.answer import answer_question
from rag.generation.llm_router import TieredLLMRouter
from rag.ingest.pipeline import get_corpus_version, run_ingest
from rag.interfaces import KeywordIndex, LLMClient, Reranker, SemanticCache
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.vector import VectorRetriever


def _build_single_provider(provider: str, settings: Settings) -> LLMClient:
    if provider == "gemini":
        return GeminiLLMClient(
            api_key=settings.llm.gemini_api_key,
            model=settings.llm.gemini_model,
            temperature=settings.llm.temperature,
            max_tokens=settings.llm.max_tokens,
        )
    if provider == "groq":
        return GroqLLMClient(
            api_key=settings.llm.groq_api_key,
            model=settings.llm.groq_model,
            temperature=settings.llm.temperature,
            max_tokens=settings.llm.max_tokens,
            timeout_seconds=settings.llm.timeout_seconds,
        )
    if provider == "ollama":
        return OllamaLLMClient(
            base_url=settings.llm.ollama_base_url,
            model=settings.llm.ollama_model,
            temperature=settings.llm.temperature,
            max_tokens=settings.llm.max_tokens,
            timeout_seconds=settings.llm.timeout_seconds,
        )
    raise ValueError(f"Unsupported LLM provider: {provider}")


def create_llm_client(settings: Settings) -> LLMClient:
    """Instantiate either a single LLMClient or the TieredLLMRouter."""
    provider = settings.llm.provider
    if provider == "tiered" or settings.llm.tiered_routing.enabled:
        providers: dict[str, LLMClient] = {}
        labels = {
            "ollama": f"ollama:{settings.llm.ollama_model}",
            "groq": f"groq:{settings.llm.groq_model}",
            "gemini": f"gemini:{settings.llm.gemini_model}",
        }
        # Always register Ollama (availability checked at call time with graceful fallback)
        providers["ollama"] = _build_single_provider("ollama", settings)
        if settings.llm.groq_api_key:
            providers["groq"] = _build_single_provider("groq", settings)
        if settings.llm.gemini_api_key:
            providers["gemini"] = _build_single_provider("gemini", settings)
        return TieredLLMRouter(
            providers=providers,
            settings=settings.llm.tiered_routing,
            provider_labels=labels,
        )
    return _build_single_provider(provider, settings)


def _build_runtime(settings: Settings) -> tuple[SentenceTransformerEmbedder, ChromaVectorStore]:
    embedder = SentenceTransformerEmbedder(
        model_name=settings.embedding.model_name,
        device=settings.embedding.device,
        batch_size=settings.embedding.batch_size,
    )
    store = ChromaVectorStore(
        persist_dir=settings.vector_store.persist_dir,
        collection_name=settings.vector_store.collection_name,
    )
    return embedder, store


def _build_cache(settings: Settings) -> SemanticCache | None:
    if not settings.semantic_cache.enabled:
        return None
    return ChromaSemanticCache(
        persist_dir=settings.vector_store.persist_dir,
        collection_name=settings.semantic_cache.collection_name,
        ttl_seconds=settings.semantic_cache.ttl_seconds,
    )


def _build_keyword_index(settings: Settings) -> KeywordIndex | None:
    if not settings.retrieval.hybrid_enabled:
        return None
    return BM25KeywordIndex(persist_path=settings.retrieval.bm25_path)


def _build_retriever(
    settings: Settings,
    embedder: SentenceTransformerEmbedder,
    store: ChromaVectorStore,
    keyword_index: KeywordIndex | None,
) -> VectorRetriever | HybridRetriever:
    vector_retriever = VectorRetriever(embedder, store, top_k=settings.retrieval.top_k)
    if keyword_index is None:
        return vector_retriever
    reranker: Reranker | None = (
        CrossEncoderReranker(
            model_name=settings.retrieval.reranker_model,
            device=settings.embedding.device,
        )
        if settings.retrieval.reranker_enabled
        else None
    )
    return HybridRetriever(
        vector_retriever,
        keyword_index,
        top_k=settings.retrieval.top_k,
        candidate_top_k=settings.retrieval.candidate_top_k,
        rrf_k=settings.retrieval.rrf_k,
        reranker=reranker,
    )


def _cmd_ingest(settings: Settings) -> int:
    embedder, store = _build_runtime(settings)
    cache = _build_cache(settings)
    keyword_index = _build_keyword_index(settings)
    summary = run_ingest(
        settings,
        embedder,
        store,
        semantic_cache=cache,
        keyword_index=keyword_index,
    )
    print(
        f"Ingest complete: processed={summary.processed_files}, "
        f"skipped={summary.skipped_files}, deleted={summary.deleted_files}, "
        f"chunks_upserted={summary.chunks_upserted}"
    )
    if summary.errors:
        print("Errors:", file=sys.stderr)
        for err in summary.errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    return 0


def _print_result(
    question: str,
    retriever: VectorRetriever | HybridRetriever,
    llm: LLMClient,
    settings: Settings,
    pasted_code: str | None = None,
    cache: SemanticCache | None = None,
) -> None:
    corpus_version = get_corpus_version(settings.ingest.manifest_path)
    result = answer_question(
        question,
        retriever,
        llm,
        settings,
        pasted_code=pasted_code,
        cache=cache,
        corpus_version=corpus_version,
    )
    meta = f"Intent: {result.intent.value}"
    if result.provider_used:
        meta += f" | Provider: {result.provider_used}"
    if result.cache_hit:
        meta += " | Cache Hit"
    print(f"\n[{meta}]")
    print(result.answer)
    if result.citations:
        print(f"\nVerified citations: {', '.join(result.citations)}")
    if result.invalid_citations:
        print(f"Stripped invalid citations: {', '.join(result.invalid_citations)}")


def _cmd_ask(settings: Settings, question: str, code_file: Path | None) -> int:
    embedder, store = _build_runtime(settings)
    llm = create_llm_client(settings)
    cache = _build_cache(settings)
    keyword_index = _build_keyword_index(settings)
    retriever = _build_retriever(settings, embedder, store, keyword_index)
    pasted_code = code_file.read_text(encoding="utf-8") if code_file else None
    _print_result(question, retriever, llm, settings, pasted_code=pasted_code, cache=cache)
    return 0


def _cmd_chat(settings: Settings) -> int:
    embedder, store = _build_runtime(settings)
    llm = create_llm_client(settings)
    cache = _build_cache(settings)
    keyword_index = _build_keyword_index(settings)
    retriever = _build_retriever(settings, embedder, store, keyword_index)

    print("Personal RAG Assistant (Phase 1 CLI). Type 'exit' to quit, '/code' to paste a snippet.")
    while True:
        try:
            user_input = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0

        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit", "/exit", "/quit"}:
            print("Goodbye.")
            return 0

        pasted_code: str | None = None
        question = user_input
        if user_input == "/code":
            print("Paste your code below. End with a single line containing 'EOF':")
            lines: list[str] = []
            while True:
                line = input()
                if line.strip() == "EOF":
                    break
                lines.append(line)
            pasted_code = "\n".join(lines)
            question = input("Question about this code> ").strip() or "Explain this code."

        _print_result(question, retriever, llm, settings, pasted_code=pasted_code, cache=cache)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Personal RAG Assistant CLI")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="Scan docs/ and update the local vector index")

    ask_parser = sub.add_parser("ask", help="Ask a single question")
    ask_parser.add_argument("question", help="Question to ask")
    ask_parser.add_argument("--code", type=Path, default=None, help="Optional path to a code file")

    sub.add_parser("chat", help="Start interactive Q&A session")

    args = parser.parse_args(argv)
    settings = load_settings(config_path=args.config)

    if args.command == "ingest":
        return _cmd_ingest(settings)
    if args.command == "ask":
        return _cmd_ask(settings, args.question, args.code)
    if args.command == "chat":
        return _cmd_chat(settings)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

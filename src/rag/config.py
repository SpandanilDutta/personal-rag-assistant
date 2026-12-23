"""Typed configuration loader combining config.yaml and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

VALID_LLM_PROVIDERS = ("gemini", "groq", "ollama", "tiered")
BASE_LLM_PROVIDERS = ("gemini", "groq", "ollama")


@dataclass(frozen=True)
class TieredRoutingSettings:
    enabled: bool = False
    short_max_chars: int = 1800
    medium_max_chars: int = 6000
    fallback_order: tuple[str, ...] = ("ollama", "groq", "gemini")


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    gemini_model: str
    groq_model: str
    ollama_model: str
    ollama_base_url: str
    gemini_api_key: str
    groq_api_key: str
    temperature: float
    max_tokens: int
    timeout_seconds: int
    tiered_routing: TieredRoutingSettings = field(default_factory=TieredRoutingSettings)


@dataclass(frozen=True)
class EmbeddingSettings:
    model_name: str
    device: str
    batch_size: int


@dataclass(frozen=True)
class VectorStoreSettings:
    persist_dir: Path
    collection_name: str


@dataclass(frozen=True)
class IngestSettings:
    docs_dir: Path
    manifest_path: Path
    chunk_target_tokens: int
    chunk_min_tokens: int
    chunk_max_tokens: int
    chunk_overlap_ratio: float


@dataclass(frozen=True)
class RetrievalSettings:
    top_k: int
    min_relevance_score: float
    hybrid_enabled: bool = True
    reranker_enabled: bool = True
    candidate_top_k: int = 20
    rrf_k: int = 60
    bm25_path: Path = Path("store/bm25.pkl")
    reranker_model: str = "BAAI/bge-reranker-base"


@dataclass(frozen=True)
class SemanticCacheSettings:
    enabled: bool = True
    similarity_threshold: float = 0.97
    collection_name: str = "semantic_cache"
    ttl_seconds: int | None = 86400


@dataclass(frozen=True)
class UserProfileSettings:
    background: str = ""
    currently_learning: str = ""
    experience_level: str = ""
    preferences: str = ""


@dataclass(frozen=True)
class StorageSettings:
    backend: str = "local"  # local | s3
    local_dir: Path = Path("store/uploads")
    presign_expiry_seconds: int = 900
    max_upload_mb: int = 25
    max_zip_files: int = 100
    s3_bucket: str = ""
    s3_prefix: str = "rag-assistant"
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""


@dataclass(frozen=True)
class APISettings:
    database_url: str = "sqlite:///store/rag_assistant.db"
    cors_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )


@dataclass(frozen=True)
class WebSearchSettings:
    enabled: bool = True
    max_results: int = 5


@dataclass(frozen=True)
class ProviderUsageLimit:
    requests_per_day: int = 0
    tokens_per_day: int = 0
    unlimited: bool = False


@dataclass(frozen=True)
class UsageLimitsSettings:
    gemini: ProviderUsageLimit = field(
        default_factory=lambda: ProviderUsageLimit(
            requests_per_day=1500, tokens_per_day=1000000, unlimited=False
        )
    )
    groq: ProviderUsageLimit = field(
        default_factory=lambda: ProviderUsageLimit(
            requests_per_day=14400, tokens_per_day=500000, unlimited=False
        )
    )
    ollama: ProviderUsageLimit = field(
        default_factory=lambda: ProviderUsageLimit(
            requests_per_day=0, tokens_per_day=0, unlimited=True
        )
    )


@dataclass(frozen=True)
class Settings:
    llm: LLMSettings
    embedding: EmbeddingSettings
    vector_store: VectorStoreSettings
    ingest: IngestSettings
    retrieval: RetrievalSettings
    semantic_cache: SemanticCacheSettings = field(default_factory=SemanticCacheSettings)
    storage: StorageSettings = field(default_factory=StorageSettings)
    api: APISettings = field(default_factory=APISettings)
    user_profile: UserProfileSettings = field(default_factory=UserProfileSettings)
    web_search: WebSearchSettings = field(default_factory=WebSearchSettings)
    usage_limits: UsageLimitsSettings = field(default_factory=UsageLimitsSettings)


def load_settings(
    config_path: Path | str = Path("config.yaml"),
    env_path: Path | str | None = Path(".env"),
) -> Settings:
    """Load non-secret settings from YAML and secrets/overrides from .env."""
    if env_path is not None:
        load_dotenv(dotenv_path=env_path, override=False)
    else:
        load_dotenv(override=False)

    cfg_file = Path(config_path)
    raw: dict[str, Any] = {}
    if cfg_file.exists():
        with cfg_file.open("r", encoding="utf-8") as fh:
            loaded = yaml.safe_load(fh)
            if isinstance(loaded, dict):
                raw = loaded

    llm_raw = raw.get("llm", {})
    emb_raw = raw.get("embedding", {})
    vs_raw = raw.get("vector_store", {})
    ing_raw = raw.get("ingest", {})
    ret_raw = raw.get("retrieval", {})
    cache_raw = raw.get("semantic_cache", {})
    if not isinstance(cache_raw, dict):
        cache_raw = {}
    storage_raw = raw.get("storage", {})
    if not isinstance(storage_raw, dict):
        storage_raw = {}
    api_raw = raw.get("api", {})
    if not isinstance(api_raw, dict):
        api_raw = {}
    profile_raw = raw.get("user_profile", {})
    if not isinstance(profile_raw, dict):
        profile_raw = {}
    web_raw = raw.get("web_search", {})
    if not isinstance(web_raw, dict):
        web_raw = {}
    limits_raw = raw.get("usage_limits", {})
    if not isinstance(limits_raw, dict):
        limits_raw = {}

    provider = os.getenv("LLM_PROVIDER") or str(llm_raw.get("provider", "gemini"))
    provider = provider.strip().lower()
    if provider not in VALID_LLM_PROVIDERS:
        raise ValueError(
            f"Unsupported LLM provider '{provider}'. Must be one of {VALID_LLM_PROVIDERS}."
        )

    ollama_base_url = os.getenv("OLLAMA_BASE_URL") or str(
        llm_raw.get("ollama_base_url", "http://localhost:11434")
    )

    tiered_raw = llm_raw.get("tiered_routing", {})
    if not isinstance(tiered_raw, dict):
        tiered_raw = {}
    raw_fallback = tiered_raw.get("fallback_order", ["ollama", "groq", "gemini"])
    fallback_order = tuple(
        str(p).strip().lower()
        for p in raw_fallback
        if str(p).strip().lower() in BASE_LLM_PROVIDERS
    ) or ("ollama", "groq", "gemini")

    tiered_routing = TieredRoutingSettings(
        enabled=bool(tiered_raw.get("enabled", False)) or provider == "tiered",
        short_max_chars=int(tiered_raw.get("short_max_chars", 1800)),
        medium_max_chars=int(tiered_raw.get("medium_max_chars", 6000)),
        fallback_order=fallback_order,
    )
    if (
        tiered_routing.short_max_chars <= 0
        or tiered_routing.medium_max_chars < tiered_routing.short_max_chars
    ):
        raise ValueError("Invalid tiered_routing char thresholds in config.yaml.")

    llm = LLMSettings(
        provider=provider,
        gemini_model=str(llm_raw.get("gemini_model", "gemini-2.5-flash")),
        groq_model=str(llm_raw.get("groq_model", "llama-3.1-8b-instant")),
        ollama_model=str(llm_raw.get("ollama_model", "llama3.1:8b")),
        ollama_base_url=ollama_base_url.rstrip("/"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        temperature=float(llm_raw.get("temperature", 0.2)),
        max_tokens=int(llm_raw.get("max_tokens", 2500)),
        timeout_seconds=int(llm_raw.get("timeout_seconds", 60)),
        tiered_routing=tiered_routing,
    )

    embedding = EmbeddingSettings(
        model_name=str(emb_raw.get("model_name", "BAAI/bge-small-en-v1.5")),
        device=str(emb_raw.get("device", "cpu")),
        batch_size=int(emb_raw.get("batch_size", 32)),
    )

    vector_store = VectorStoreSettings(
        persist_dir=Path(vs_raw.get("persist_dir", "store/chroma")),
        collection_name=str(vs_raw.get("collection_name", "personal_rag")),
    )

    ingest = IngestSettings(
        docs_dir=Path(ing_raw.get("docs_dir", "docs")),
        manifest_path=Path(ing_raw.get("manifest_path", "store/manifest.json")),
        chunk_target_tokens=int(ing_raw.get("chunk_target_tokens", 400)),
        chunk_min_tokens=int(ing_raw.get("chunk_min_tokens", 250)),
        chunk_max_tokens=int(ing_raw.get("chunk_max_tokens", 500)),
        chunk_overlap_ratio=float(ing_raw.get("chunk_overlap_ratio", 0.12)),
    )

    if ingest.chunk_min_tokens <= 0 or ingest.chunk_max_tokens < ingest.chunk_min_tokens:
        raise ValueError("Invalid chunk token bounds in config.yaml.")
    if not (0.0 <= ingest.chunk_overlap_ratio < 0.5):
        raise ValueError("chunk_overlap_ratio must be in [0.0, 0.5).")

    retrieval = RetrievalSettings(
        top_k=int(ret_raw.get("top_k", 5)),
        min_relevance_score=float(ret_raw.get("min_relevance_score", 0.35)),
        hybrid_enabled=bool(ret_raw.get("hybrid_enabled", True)),
        reranker_enabled=bool(ret_raw.get("reranker_enabled", True)),
        candidate_top_k=int(ret_raw.get("candidate_top_k", 20)),
        rrf_k=int(ret_raw.get("rrf_k", 60)),
        bm25_path=Path(ret_raw.get("bm25_path", "store/bm25.pkl")),
        reranker_model=str(ret_raw.get("reranker_model", "BAAI/bge-reranker-base")),
    )

    if retrieval.top_k <= 0:
        raise ValueError("retrieval.top_k must be > 0.")
    if not (0.0 <= retrieval.min_relevance_score <= 1.0):
        raise ValueError("retrieval.min_relevance_score must be in [0.0, 1.0].")

    raw_ttl = cache_raw.get("ttl_seconds", 86400)
    ttl_seconds = int(raw_ttl) if raw_ttl is not None else None
    if ttl_seconds is not None and ttl_seconds <= 0:
        ttl_seconds = None

    semantic_cache = SemanticCacheSettings(
        enabled=bool(cache_raw.get("enabled", True)),
        similarity_threshold=float(cache_raw.get("similarity_threshold", 0.97)),
        collection_name=str(cache_raw.get("collection_name", "semantic_cache")),
        ttl_seconds=ttl_seconds,
    )
    if not (0.0 < semantic_cache.similarity_threshold <= 1.0):
        raise ValueError("semantic_cache.similarity_threshold must be in (0.0, 1.0].")

    storage_backend = (
        os.getenv("STORAGE_BACKEND") or str(storage_raw.get("backend", "local"))
    ).strip().lower()
    if storage_backend not in ("local", "s3"):
        raise ValueError("storage.backend must be 'local' or 's3'.")

    storage = StorageSettings(
        backend=storage_backend,
        local_dir=Path(storage_raw.get("local_dir", "store/uploads")),
        presign_expiry_seconds=int(storage_raw.get("presign_expiry_seconds", 900)),
        max_upload_mb=int(storage_raw.get("max_upload_mb", 25)),
        max_zip_files=int(storage_raw.get("max_zip_files", 100)),
        s3_bucket=os.getenv("S3_BUCKET", "").strip(),
        s3_prefix=os.getenv("S3_PREFIX", "rag-assistant").strip().strip("/"),
        s3_region=os.getenv("AWS_REGION", "us-east-1").strip(),
        s3_endpoint_url=os.getenv("S3_ENDPOINT_URL", "").strip(),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "").strip(),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "").strip(),
    )

    cors_raw = api_raw.get(
        "cors_origins", ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    api = APISettings(
        database_url=os.getenv("DATABASE_URL", "").strip()
        or "sqlite:///store/rag_assistant.db",
        cors_origins=tuple(str(o).strip() for o in cors_raw if str(o).strip()),
    )

    user_profile = UserProfileSettings(
        background=str(profile_raw.get("background", "") or "").strip(),
        currently_learning=str(profile_raw.get("currently_learning", "") or "").strip(),
        experience_level=str(profile_raw.get("experience_level", "") or "").strip(),
        preferences=str(profile_raw.get("preferences", "") or "").strip(),
    )

    web_search = WebSearchSettings(
        enabled=bool(web_raw.get("enabled", True)),
        max_results=max(1, int(web_raw.get("max_results", 5))),
    )

    def _parse_limit(key: str, default: ProviderUsageLimit) -> ProviderUsageLimit:
        item = limits_raw.get(key, {})
        if not isinstance(item, dict):
            return default
        return ProviderUsageLimit(
            requests_per_day=int(item.get("requests_per_day", default.requests_per_day)),
            tokens_per_day=int(item.get("tokens_per_day", default.tokens_per_day)),
            unlimited=bool(item.get("unlimited", default.unlimited)),
        )

    defaults = UsageLimitsSettings()
    usage_limits = UsageLimitsSettings(
        gemini=_parse_limit("gemini", defaults.gemini),
        groq=_parse_limit("groq", defaults.groq),
        ollama=_parse_limit("ollama", defaults.ollama),
    )

    return Settings(
        llm=llm,
        embedding=embedding,
        vector_store=vector_store,
        ingest=ingest,
        retrieval=retrieval,
        semantic_cache=semantic_cache,
        storage=storage,
        api=api,
        user_profile=user_profile,
        web_search=web_search,
        usage_limits=usage_limits,
    )

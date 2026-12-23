# Personal RAG Assistant

> A local-first, zero-cost, context-aware RAG assistant for your own documents, source code, and photos—featuring a multi-chat React streaming UI, FastAPI + PostgreSQL backend, S3/local object storage, hybrid BM25 + vector retrieval, tiered LLM routing, and a 5-pillar evaluation suite.

---

## Key Capabilities

### Core RAG Engine (`src/rag/`)
- **Multi-Format Ingestion & OCR:** Parses `.pdf` (PyMuPDF with header/footer/page-number cleanup), `.md`, `.txt`, source code (`.py`, `.java`, `.js`, `.ts`, etc.), and images (`.png`, `.jpg`, `.jpeg`, `.webp`) via `rapidocr-onnxruntime`, plus safe `.zip` extraction with Zip Slip protection.
- **Structure- & AST-Aware Chunking:** Uses `BAAI/bge-small-en-v1.5` tokenization, Python `ast` and Java class/method-aware splitting (retaining parent class & annotation context), Markdown table/code-block/list preservation, recursive fallback, and `[Document: ... | Section: ...]` context prefixing.
- **Hybrid Search + Reranking:** Combines dense Chroma vector search (`BAAI/bge-small-en-v1.5`) and `BM25Okapi` keyword search (`rank_bm25`) via Reciprocal Rank Fusion (RRF), with optional `CrossEncoder` reranking (`top_k=20 -> 5`).
- **Intent & Depth Routing:** Classifies queries into `DOCUMENT_GROUNDED`, `CODE_UNDERSTANDING`, `TECHNICAL_KNOWLEDGE`, or `OUT_OF_SCOPE` (never rejecting pasted/uploaded code on low vector scores), and adapts response depth (`QUICK`, `CONCEPTUAL`, `COMPARISON`, `DEEP_ANALYSIS`, `IMPLEMENTATION`, `DEBUGGING`).
- **3-Tier Source Transparency & Citation Validation:** Separates *From your documents* (`[chunk_id]` citations verified against retrieved chunks), *General technical knowledge*, and *Code/context inferences*, with prompt-injection defense marking retrieved passages & web snippets as untrusted data.
- **Tiered LLM Routing & Streaming:** Supports single-provider mode (`gemini`, `groq`, `ollama`) or `tiered` complexity routing (`Ollama -> Groq -> Gemini`) with graceful fallback and real-time token streaming.
- **Semantic Caching & Usage Tracking:** Persistent Chroma semantic cache (`similarity_threshold: 0.97`, bypassed on follow-up history or web search, auto-invalidated on ingest) plus per-provider token/request usage tracking.
- **Optional Free Web Search:** Zero-key DuckDuckGo (`ddgs`) search toggle returning clickable web source cards alongside document citations.

### Multi-Chat Web App (`src/api/` + `frontend/`)
- **Layered FastAPI Backend:** `controllers -> services -> repositories -> entities` with SSE streaming (`POST /api/chats/{id}/ask/stream`), soft delete, rename, AI auto-titling, `GET /api/usage`, and per-`chat_id` isolation in Chroma, BM25, and object storage.
- **PostgreSQL + S3 / Local Storage:** SQLAlchemy 2.0 + `psycopg` persistence (`chats`, `chat_files`, `messages`, `usage_logs`) and `FileStorage` supporting AWS S3 / MinIO / Cloudflare R2 (via presigned URLs) or local disk.
- **React + Vite + Tailwind UI:** Light/Dark themes, collapsible sidebar, drag-and-drop uploader, paste text/code modal, GFM Markdown + syntax-highlighted code blocks with Copy button, clickable citation drawer, `Web` search toggle, and top-bar `UsageMeter`.

---

## Architecture

```
                         +-----------------------------+
                         |   React + Vite + Tailwind   |
                         |  (SSE Stream, Citations,    |
                         |   UsageMeter, Web Toggle)   |
                         +--------------+--------------+
                                        | HTTP / SSE
                         +--------------v--------------+
                         |      FastAPI Layered API    |
                         | Controllers -> Services ->  |
                         |   Repositories -> Entities  |
                         +------+---------------+------+
                                |               |
               +----------------+               +-----------------+
               v                                                  v
+------------------------------+                 +--------------------------------+
|  PostgreSQL + Object Storage |                 |      src/rag/ Core Engine      |
|  - chats / chat_files /      |                 |  Ingest: Parser/OCR -> Chunker |
|    messages / usage_logs     |                 |  Retrieve: Vector + BM25 (RRF) |
|  - AWS S3 (presigned) /      |                 |            + Reranker          |
|    LocalFileStorage          |                 |  Generate: Router -> Prompt -> |
+------------------------------+                 |    Tiered LLM -> Validator     |
                                                 |  Cache: Chroma Semantic Cache  |
                                                 |  Web: DuckDuckGo (ddgs)        |
                                                 +--------------------------------+
```

---

## Phase 3: 5-Pillar Evaluation Benchmark (`eval/`)

Isolated evaluation over `eval/fixtures/` and `eval/questions.jsonl` (30+ test cases across 5 pillars, with semantic cache disabled and zero impact on `store/` or PostgreSQL):

| Pillar | Retrieval-Only Score | End-to-End Highlights |
|---|---|---|
| **Overall (5 Pillars Combined)** | **93.81%** | — |
| **Document Retrieval** | — | **97.92%** overall, **1.00** Faithfulness |
| **Code Understanding** | — | **100%** accuracy |
| **General Technical** | Covered | Zero fake document citations |
| **Unavailable Info** | Covered | Honest non-fabrication |
| **Out-of-Scope Rejection** | Covered | Clean scope refusal |

---

## Local Setup

### 1. Clone & Configure Environment
```bash
git clone https://github.com/<your-username>/<repo-name>.git
cd <repo-name>
cp .env.example .env
```
Edit `.env` with your free-tier keys (`GEMINI_API_KEY`, `GROQ_API_KEY`, or local `OLLAMA_BASE_URL`), `DATABASE_URL`, and optional S3 credentials. **Never commit `.env`.**

### 2. Install Python Package & Dependencies
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-deps
```

### 3. Start PostgreSQL (Optional, via Docker)
```bash
docker compose up -d
```

### 4. Run Backend API & Frontend Dev Server
```bash
# Terminal 1: FastAPI backend (http://localhost:8000)
uvicorn src.api.main:app --reload --port 8000

# Terminal 2: React + Vite UI (http://localhost:5173)
cd frontend
npm install
npm run dev
```

### 5. CLI & Evaluation Usage
```bash
# Ingest local docs/ into Chroma & BM25
python -m rag.cli ingest

# Interactive CLI Q&A
python -m rag.cli ask

# Run 5-pillar evaluation (retrieval-only, 0 LLM calls)
python -m eval.run_eval --retrieval-only

# Compare Vector-only vs Hybrid BM25 + RRF
python -m eval.run_eval --compare-hybrid --no-judge
```

### 6. Run Tests & Production Frontend Build
```bash
pytest -q
cd frontend && npm run build
```

---

## Contributing & Security
- See [CONTRIBUTING.md](CONTRIBUTING.md) for fork, branch, test, and Pull Request guidelines.
- See [SECURITY.md](SECURITY.md) for secret-handling rules and vulnerability reporting.
- Licensed under the [MIT License](LICENSE).

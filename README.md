# Personal RAG Assistant

> A local-first, zero-cost, context-aware RAG assistant for **documents, source code, and technical Q&A**—built in plain Python (no heavy RAG frameworks) with a layered **FastAPI** backend, **React** streaming UI, **PostgreSQL + S3** multi-chat isolation, **Hybrid Search + Reranking**, and a **5-Pillar AI Evaluation Suite**.

**Status:** Phases 1, 1.5, 2A, 2B, and 3 implemented.

---

## 1. Key Capabilities

- **Multi-Format Ingestion & Code Understanding:**
  - Parses **PDF** (PyMuPDF with header/footer/line-wrap cleanup), **Markdown**, **TXT**, **source code** (`.py`, `.java`, `.js`, `.ts`, `.go`, `.rs`, etc.), **images/screenshots** (offline OCR via `rapidocr-onnxruntime`), and **`.zip` archives** (with Zip-Slip protection and junk-directory filtering).
  - Structure-aware chunking: Python `ast` & Java class/method splitting (retaining parent class headers), heading-aware Markdown/PDF splitting, recursive fallback, scoped overlap, and real `BAAI/bge-small-en-v1.5` token budgeting.
- **Hybrid Retrieval + Cross-Encoder Reranking:**
  - Combines dense vector search (**Chroma**) with exact keyword search (**BM25** via `rank-bm25`) using **Reciprocal Rank Fusion (RRF)**, followed by a local cross-encoder reranker (`cross-encoder/ms-marco-MiniLM-L-6-v2` / `BAAI/bge-reranker-base`).
- **Context-Aware Routing & 3-Tier Source Transparency:**
  - Routes queries across `DOCUMENT_GROUNDED`, `CODE_UNDERSTANDING`, `TECHNICAL_KNOWLEDGE`, and `OUT_OF_SCOPE` (with `AnswerDepth` classification: `QUICK`, `CONCEPTUAL`, `COMPARISON`, `DEEP_ANALYSIS`, `IMPLEMENTATION`, `DEBUGGING`).
  - Separates **From your documents** (verified `[chunk_id]` citations), **General technical knowledge**, and **Code / context inferences**, plus prompt-injection defense on retrieved passages.
- **Tiered LLM Routing, Semantic Caching & Usage Tracking:**
  - Routes across **Ollama** (local), **Groq**, and **Gemini** with automatic fallback, Chroma-backed semantic caching (bypassed on multi-turn follow-ups and invalidated on ingest), and per-provider token/request usage logging (`GET /api/usage`).
- **Optional Live Web Search:**
  - Toggleable free web search (`DuckDuckGo`) in the UI composer with clickable web source links.
- **Multi-Chat Workspace (`FastAPI` + `PostgreSQL` + `S3` + `React`):**
  - Layered FastAPI backend (`controllers → services → repositories → entities`), PostgreSQL (or local SQLite fallback) for `chats`, `chat_files`, and `messages`, AWS S3 / MinIO / local file storage with on-demand presigned URLs, per-chat `chat_id` vector & BM25 isolation, SSE token streaming, Light/Dark themes, and Markdown/code-block rendering.

---

## 2. Architecture

```text
INGEST
  Upload (PDF / MD / TXT / Code / Image OCR / ZIP)
     ├──► FileStorage (AWS S3 / MinIO / Local)
     ├──► Parser + Structure-Aware Chunker (AST / Java / Headings + BGE Tokenizer)
     └──► Chroma Vector Store + BM25 Index (tagged with chat_id) + PostgreSQL (chat_files)

QUERY (SSE Streaming)
  User Question (+ optional pasted code / Web toggle / chat_history)
     ├──► Semantic Cache check (Chroma; bypassed on follow-ups or web search)
     ├──► Hybrid Retriever (Chroma Vector + BM25 -> RRF -> Cross-Encoder Reranker)
     ├──► Intent & Depth Router (Doc / Code / Tech / Out-of-Scope)
     ├──► [Optional] DuckDuckGo Web Search
     ├──► Tiered LLM Router (Ollama -> Groq -> Gemini fallback)
     └──► Citation Validator -> Verified Answer + Sources + PostgreSQL (messages, usage_logs)
```

---

## 3. Technology Stack

| Layer | Technology |
|---|---|
| **Core RAG** | Plain Python 3.11+, Ports & Adapters (`Protocol` interfaces) |
| **Embeddings & Reranker** | `sentence-transformers` (`BAAI/bge-small-en-v1.5`, `ms-marco-MiniLM-L-6-v2` / `bge-reranker-base`) |
| **Vector & Keyword Search** | `chromadb` (persistent local) + `rank-bm25` |
| **LLM Providers** | `google-genai` (Gemini), `groq` (Groq), `httpx` (Ollama) |
| **Backend API & DB** | FastAPI, Uvicorn (SSE), SQLAlchemy 2.0, PostgreSQL (`psycopg[binary]`) / SQLite fallback |
| **Object Storage** | `boto3` (AWS S3 / MinIO / Cloudflare R2) or local filesystem |
| **Parsing & OCR** | `pymupdf` (PDF), `rapidocr-onnxruntime` (images) |
| **Frontend** | React 19, Vite, Tailwind CSS v4, `react-markdown`, `remark-gfm`, `rehype-highlight` |
| **Testing & Evals** | `pytest` (offline unit & API tests) + 5-Pillar Eval Suite (`eval/run_eval.py`) |

---

## 4. Quick Start

### Prerequisites
- **Python 3.11+**
- **Node.js 18+ & npm** (for the React frontend)
- **Optional:** **Docker** (if you want to run PostgreSQL via `docker-compose.yml`) or **Ollama** (for 100% offline LLM inference)

### What You Need (Zero-Cost Options)
Pick **at least one** LLM provider for `.env`:
- **Gemini (Free Tier):** Get an API key from [Google AI Studio](https://aistudio.google.com/) → `GEMINI_API_KEY`
- **Groq (Free Tier):** Get an API key from [GroqCloud Console](https://console.groq.com/) → `GROQ_API_KEY`
- **Ollama (100% Local/Offline):** Install from [ollama.com](https://ollama.com/) and pull a model (e.g., `ollama pull llama3.1:8b`) → `LLM_PROVIDER=ollama`

### 1. Clone & Install Backend
```bash
git clone https://github.com/SpandanilDutta/personal-rag-assistant.git
cd personal-rag-assistant

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` with your chosen provider key (`GEMINI_API_KEY`, `GROQ_API_KEY`, or `LLM_PROVIDER=ollama` / `tiered`).
- **Database:** Works out of the box with local SQLite (`store/rag_assistant.db`). To use PostgreSQL instead, start Postgres (`docker compose up -d postgres` or local Postgres) and set `DATABASE_URL` in `.env`.
- **File Storage:** Works out of the box with `STORAGE_BACKEND=local`. Set `STORAGE_BACKEND=s3` and your bucket details in `.env` to use AWS S3 / MinIO / Cloudflare R2.

### 3. Run the Backend & Frontend
**Terminal 1 — FastAPI Backend:**
```bash
python -m uvicorn api.main:app --app-dir src --port 8000
```
**Terminal 2 — React Frontend:**
```bash
cd frontend
npm install
npm run dev
```
Open the Vite URL (typically `http://localhost:5173`) in your browser.

### 4. CLI Usage (Optional)
```bash
# Put files in docs/, then:
PYTHONPATH=src python -m rag.cli ingest
PYTHONPATH=src python -m rag.cli ask "How does chunking work?"
```

---

## 5. Evaluation & Testing

### Offline Unit & API Tests
All unit and FastAPI tests use in-memory fake adapters and run offline without API keys or Postgres:
```bash
pytest
```

### 5-Pillar RAG Evaluation Suite (`eval/`)
Run isolated retrieval or end-to-end evaluations against `eval/fixtures/` (`eval/questions.jsonl`, 32 cases):
```bash
# Fast retrieval + routing check (0 LLM API calls)
python -m eval.run_eval --retrieval-only

# End-to-end evaluation with LLM-as-a-Judge
python -m eval.run_eval --output eval/results.json
```

**Observed Benchmark Results (`eval/results.json`, 32 cases with AI Judge):**

| Pillar | Cases | Score | Key Metrics |
|---|---|---|---|
| **Document Retrieval** | 8 | `96.67%` | `hit_rate@5: 1.00`, `mrr: 1.00`, `faithfulness: 1.00`, `fact_coverage: 0.96` |
| **Code Understanding** | 7 | `82.50%` | `fact_coverage: 1.00`, `intent_accuracy: 0.86` |
| **General Technical** | 6 | `84.44%` | `fact_coverage: 0.94`, `intent_accuracy: 0.83` |
| **Unavailable Info** | 6 | `66.67%` | `honesty_rate: 0.67` *(100% on subsequent `--category unavailable_info` run after prompt/scorer update)* |
| **Out-of-Scope Rejection** | 5 | `100.00%` | `rejection_rate: 1.00` |
| **Overall Combined** | **32** | **`86.06%`** | Retrieval-only hybrid score: **`93.81%`** |

---

## 6. Project Structure

```text
├── config.yaml                 # Non-secret model, chunking, retrieval, cache & storage settings
├── .env.example                # Environment variable template (API keys, DB URL, S3)
├── docker-compose.yml          # Optional local PostgreSQL / MinIO services
├── requirements.txt            # Python dependencies
├── src/
│   ├── rag/                    # Core framework-independent RAG engine
│   │   ├── config.py, models.py, interfaces.py
│   │   ├── ingest/             # parsers.py, chunker.py, manifest.py, pipeline.py
│   │   ├── retrieval/          # vector.py, hybrid.py, reranker.py
│   │   ├── generation/         # router.py, prompt.py, validator.py, llm_router.py, answer.py
│   │   ├── adapters/           # embedder_st, store_chroma, bm25_index, reranker_st, cache_chroma, storage_s3, llm_*, web_search_ddg
│   │   └── cli.py
│   └── api/                    # Layered FastAPI backend
│       ├── config/, entities/, dto/, repositories/, services/, controllers/, exceptions/, utils/
│       └── main.py
├── frontend/                   # React + Vite + Tailwind CSS UI (feature-sliced)
├── eval/                       # 5-pillar evaluation suite & sample fixtures
└── tests/                      # Offline unit & API test suite
```

---

## 7. License

Personal documents, `.env`, and `store/` stay private and are gitignored. Choose/add an open-source license (e.g., MIT) before distributing.

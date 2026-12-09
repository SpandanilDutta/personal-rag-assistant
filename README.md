# Personal RAG Assistant

> A local, zero-cost assistant that answers questions from **my own documents** (papers, PDFs, notes, code, markdown) and **always shows where the answer came from**.

**Status:** Planning. This README is the source of truth. Update it when decisions change.

---

## 1. What this is

RAG (Retrieval-Augmented Generation) means the assistant does not answer from the model's memory. Instead it:

1. Finds the most relevant passages in my documents.
2. Gives only those passages to an LLM.
3. Returns an answer with citations (file name, page or section).

If the answer is not in my documents, it must say **"I could not find this in your documents."**

### What this is NOT

- Not a model trainer. No fine-tuning. Only retrieval plus an existing LLM.
- Not a research *agent*. It does not browse the web or decide its own steps (see section 12 for the optional later upgrade).
- Not a chatbot for general knowledge. That is what ChatGPT and Gemini are for.

---

## 2. Goals and success criteria

| Goal | How I will know it works |
|---|---|
| Answers come from my documents | Every answer has at least one citation that I can open and verify |
| It admits when it doesn't know | Questions with no answer in the documents get "not found", not a guess |
| Adding a document is easy | Drop a file in `docs/`, run one command, ask questions in under 2 minutes |
| Costs nothing | Runs on a laptop with free tools and free API tiers |
| Retrieval quality is measurable | A test set of 30+ questions with known source passages, scored automatically |

---

## 3. Features by phase

### Phase 1: Core (MVP)
- Ingest PDF, Markdown and TXT files from `docs/`
- Chunk, embed and store in a local vector database
- Command-line chat: ask a question, get an answer with citations
- "Not found" behavior when retrieval is weak

### Phase 2: Quality
- Hybrid search (keyword BM25 + vector) for exact terms such as names, error codes and formulas
- Re-ranking of the top results
- Metadata filters (by file, topic, date, or tag)
- Incremental indexing: re-process only new or changed files
- Simple web UI (Streamlit or Gradio)

### Phase 3: Evaluation
- Test set of questions with expected source passages
- Automatic scoring: retrieval hit-rate, answer faithfulness, "not found" accuracy
- Re-run the evaluation whenever chunking, embeddings or prompts change

### Phase 4: Extras (optional)
- Conversation memory for follow-up questions
- Support for DOCX, HTML pages and code files
- OCR for scanned PDFs
- Summaries of a single document (map-reduce)
- Research-agent extension (section 12)

---

## 4. Architecture

```
            INGEST (run when documents change)
docs/  ->  [Parser]  ->  [Chunker]  ->  [Embedder]  ->  [Vector store + keyword index]
(PDF/MD/TXT)  text +       passages +     vectors          store/ (local folder)
              page info    metadata

            QUERY (every question)
Question -> [Query rewrite (optional)] -> [Hybrid retrieval: top 20]
         -> [Re-rank: top 5] -> [Prompt builder] -> [LLM] -> Answer + citations
                                      |
                       low relevance score? -> "Not found in your documents"
```

### Key design decisions

1. **One pipeline, not many agents.** A single retrieve-then-answer flow is easier to test and cheaper to run.
2. **Everything behind interfaces.** `embed()`, `retrieve()`, `generate()` are small functions or classes, so the free provider can be swapped later without rewriting the app.
3. **Citations are mandatory.** Each chunk keeps `source_file`, `page`, `section`, `chunk_id`. The prompt requires the model to cite chunk IDs, and the code checks that the cited IDs were actually retrieved.
4. **Local-first.** Documents and the index stay on my machine. Only the retrieved passages and the question are sent to the LLM.

---

## 5. Zero-cost technology stack

Verify current free-tier limits and licenses before committing, because they change.

| Layer | Primary choice | Alternative |
|---|---|---|
| Language | Python 3.11+ | n/a |
| PDF parsing | PyMuPDF (`pymupdf`) | `pdfplumber`, `unstructured` |
| Chunking | Custom: split by headings, then by size with overlap | LangChain or LlamaIndex splitters |
| Embeddings | Local `bge-m3` or `bge-small-en-v1.5` via `sentence-transformers` | Gemini embeddings free tier |
| Vector store | Chroma (persistent local folder) | FAISS, SQLite + `sqlite-vec` |
| Keyword search | `rank_bm25` | SQLite FTS5 |
| Re-ranker | Local cross-encoder (e.g. `bge-reranker`) | Skip in Phase 1 |
| LLM | Gemini free tier or Groq free tier | Ollama with a local model (fully offline, slower) |
| UI | CLI first, then Streamlit or Gradio | n/a |
| Config | `.env` + `config.yaml` | n/a |

**Privacy note:** free API tiers may use submitted data for provider purposes. For sensitive documents, use a local Ollama model.

**Framework note:** a plain-Python implementation (about 300 lines) is recommended first. It teaches how RAG really works. Adopt LangChain or LlamaIndex only if there is a clear reason.

---

## 6. Chunking and metadata (where quality is won or lost)

- Parse by structure first (headings, sections), then split long sections into chunks of roughly 300 to 500 tokens with 10 to 15 percent overlap.
- Never split in the middle of a table, code block or numbered list if it can be avoided.
- Store metadata with every chunk:
  `source_file`, `page`, `section_title`, `chunk_id`, `doc_type`, `date_added`, `tags`
- Prefix each chunk with its document and section title before embedding, so context is not lost.
- Clean PDFs: remove repeated headers and footers and page numbers; fix broken line wraps.
- Keep a record of file hashes so unchanged files are skipped on re-indexing.

---

## 7. Prompt and answer rules

The generation prompt must enforce:

1. Answer **only** from the provided passages.
2. Cite the chunk ID after every claim, like `[doc_name p.12]`.
3. If the passages do not contain the answer, reply exactly: `I could not find this in your documents.`
4. If passages conflict, say so and cite both.
5. Do not use outside knowledge unless the user explicitly asks, and in that case label it "outside your documents".
6. Keep answers short by default. Offer to go deeper.

Code-level safeguards (do not rely on the prompt alone):
- If the best retrieval score is below a threshold, skip the LLM and return "not found".
- Verify that every cited chunk ID exists in the retrieved set. Strip or flag invalid citations.

---

## 8. Evaluation plan

Create `eval/questions.jsonl`, with 30 to 50 entries:

```json
{"question": "...", "expected_source": "paper_x.pdf", "expected_page": 4, "answerable": true}
{"question": "...", "answerable": false}
```

Measure:

| Metric | Meaning |
|---|---|
| Retrieval hit-rate@5 | Was the expected passage in the top 5 results? |
| Answerable accuracy | Did the answer match the expected facts? (manual check at first) |
| Unanswerable accuracy | Did it say "not found" when the answer isn't in the documents? |
| Citation validity | Do all citations point to retrieved chunks? |

Rule: **no change to chunking, embedding model, or prompt is accepted unless the evaluation score stays the same or improves.**

---

## 9. Proposed repository layout

```
personal-rag-assistant/
├── README.md
├── .env.example
├── config.yaml
├── requirements.txt
├── docs/                  # my documents (gitignored)
├── store/                 # vector index and BM25 files (gitignored)
├── src/
│   ├── ingest.py          # parse, chunk, embed, index
│   ├── parsers.py         # pdf / md / txt
│   ├── chunker.py
│   ├── embedder.py        # provider interface
│   ├── retriever.py       # hybrid search + re-rank
│   ├── llm.py             # provider interface
│   ├── prompt.py
│   ├── answer.py          # retrieve -> prompt -> generate -> validate citations
│   └── cli.py
├── app/
│   └── ui.py              # Streamlit or Gradio (Phase 2)
├── eval/
│   ├── questions.jsonl
│   └── run_eval.py
└── tests/
```

Add `docs/`, `store/` and `.env` to `.gitignore`. Never commit personal documents or API keys.

---

## 10. Setup (planned)

```bash
git clone <repo-url> personal-rag-assistant
cd personal-rag-assistant
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # add GEMINI_API_KEY or GROQ_API_KEY, or set LLM_PROVIDER=ollama

# put files in docs/, then:
python -m src.ingest
python -m src.cli
```

---

## 11. Known risks

| Risk | Mitigation |
|---|---|
| Wrong passages retrieved | Hybrid search, re-ranking, evaluation set, better chunking |
| Model answers beyond the documents | Strict prompt, score threshold, citation validation |
| Messy PDFs (two columns, tables, scans) | Test parsers on my real files; add OCR only if needed |
| Questions needing the whole document | Add a separate summarization mode; do not expect plain RAG to handle it |
| Free API limits | Provider interface; local Ollama fallback; caching of repeated questions |
| Sensitive documents sent to a free API | Use local model for private files |
| Re-indexing is slow | Hash-based incremental indexing |

---

## 12. Optional later upgrade: research-agent mode

Only after Phases 1 to 3 work. Add tools that the assistant can call:

- `search_papers(query)`: search arXiv or Semantic Scholar (both have free APIs)
- `download_and_index(paper_id)`: add the paper to `docs/` and the index
- `ask_library(question)`: the existing RAG pipeline

Control cost and quality with a hard step limit (e.g. 5 searches), a maximum number of papers per run, and a requirement that the final report cites only indexed passages. Free-tier rate limits will be the main constraint.

---

## 13. Instructions for the AI coding agent

When generating code from this README:

1. Build Phase 1 only first. Do not add features from later phases.
2. Use plain Python with small modules. No heavy frameworks unless asked.
3. Put the embedder, retriever and LLM behind simple interfaces.
4. Implement citation validation and the "not found" threshold before the UI.
5. Write the evaluation script before tuning anything.
6. List every dependency in `requirements.txt` and every secret in `.env.example`.
7. Keep functions small and add basic tests for chunking and citation validation.

---

## 14. License

Choose an open license for the code (MIT or Apache-2.0). Personal documents stay private and are never committed.

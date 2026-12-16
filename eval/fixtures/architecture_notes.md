# RAG Architecture Notes

## Chunking Strategy
Documents are split by structural boundaries first (Markdown headings or Python AST / Java classes) before enforcing token limits. Target chunk size is 300 to 500 tokens with 12 percent overlap applied only within a split section. Every chunk is prefixed with `[Document: <file> | Section: <title>]` so context is preserved.

## Hybrid Retrieval & Reranking
The retriever fetches the top 20 candidates from both Chroma dense vector search and `BM25Okapi` keyword search, then merges them using Reciprocal Rank Fusion (RRF) with `rrf_k = 60`. A cross-encoder (`BAAI/bge-reranker-base`) re-scores those 20 candidates down to the top 5 passages using sigmoid-normalized scores.

## Semantic Caching & Guards
Semantic caching uses a strict cosine similarity threshold of `0.97` so paraphrased standalone questions do not collide across distinct topics. Cache keys isolate `pasted_code`, metadata `filters`, and `corpus_version`. Multi-turn follow-up queries with non-empty `chat_history` bypass the cache completely.

## Citation Verification
After generation, `validate_citations()` parses all `[chunk_id]` tokens from the LLM response and strips any ID that was not present in the retrieved candidate set.

# Codebase RAG Agent

A Retrieval-Augmented Generation (RAG) system that answers natural-language questions about a JavaScript/Express codebase. Answers are grounded in the actual source and cite real file paths, not guesses.

Ask it something like "how does soft delete work for X" or "what does `getUserPermissions` do," and it retrieves the relevant code, re-ranks it, and has an LLM answer strictly from what was retrieved. If a route turns out to be dead code, it says so instead of making up a plausible-sounding implementation.

It was originally built to answer questions about a large internal production backend, then reworked to be repo-agnostic. Point it at any JavaScript/JSX codebase with one environment variable and it will index and answer questions about that codebase instead.

---

## How it works

```
Question
   │
   ▼
Query Rewriting (LLM): resolves conversational references, normalizes phrasing
   │
   ▼
Hybrid Retrieval
   ├── Semantic search (ChromaDB + sentence-transformers)
   └── Keyword search (custom BM25, with camelCase/snake_case-aware tokenizing)
   │
   ▼
Cross-Encoder Re-Ranking: scores (question, chunk) pairs jointly, not just by vector distance
   │
   ▼
Budget-Based Context Trimming: gives the top-ranked chunks real context instead of an arbitrary cutoff
   │
   ▼
Answer Generation (LLM): grounded strictly in retrieved code, with source file citations
```

Indexing runs separately and incrementally:

```
Source files
   │
   ▼
AST-parsed with tree-sitter, chunked at function/route boundaries
   │
   ▼
Long functions split into overlapping pieces (each independently searchable by name)
   │
   ▼
Content-hash change detection: only new/changed files get re-chunked and re-embedded
   │
   ▼
ChromaDB (persistent, batched adds)
```

## Features

- **AST-based chunking**, not regex or fixed-line splitting. Uses `tree-sitter` to find real function/route boundaries and distinguish logic from plain data declarations.
- **Hybrid search**. Semantic (embedding) search catches conceptual matches, and BM25 keyword search catches exact identifier lookups that embeddings alone tend to miss.
- **Cross-encoder re-ranking** adds a second, more precise relevance pass over the combined candidate pool before anything reaches the LLM.
- **Conversational memory**: follow-up questions like "what about the other one?" get resolved against conversation history before retrieval.
- **Incremental indexing**. Re-running the indexer only touches files that actually changed, using SHA256 content hashing, instead of a full re-embed every time.
- **Repo-agnostic**. The indexing target is a single `REPO_PATH` env var, with no hardcoded assumptions about folder layout.
- **Production-hardened**: input validation, persistent per-IP rate limiting, structured logging, and graceful fallbacks at every external call (LLM, vector DB, SQLite).
- **Dockerized** as a serve-only container, with the vector DB, conversation history, and secrets all mounted in rather than baked into the image.
- **Evaluation harnesses included**: a retrieval-hit-rate eval and a stricter answer-completeness eval that checks whether specific expected terms actually appear in the generated answer, not just whether the right file was retrieved.

## Tested on

This tool was validated end-to-end against [`hagopj13/node-express-boilerplate`](https://github.com/hagopj13/node-express-boilerplate) (8k+ stars, plain JavaScript, Express/Mongoose REST API). It's a codebase the system had never seen before and shares no structure with its original target. It correctly:

- Indexed the repo cleanly (265 chunks, zero errors)
- Answered a real question about its authentication flow, citing the actual files involved (`auth.service.js`, `user.model.js`, `app.js`, an integration test file)
- Explicitly flagged what it couldn't find in the retrieved snippets (e.g. the JWT signing implementation) instead of inventing it

That's the behavior the whole pipeline is designed around: answer only from what was actually retrieved, and say so plainly when something isn't there.

## Build log

This wasn't built in one pass. It went through 21 incremental phases, from a first regex-based chunker up through hybrid search, re-ranking, Docker, and a full evaluation harness. [`PROGRESS.md`](./PROGRESS.md) has the complete phase-by-phase log: what was built, real bugs hit along the way (a ChromaDB batch-size crash, a tracking-database race condition, silent error-swallowing that hid an API quota issue as a false "quality regression"), and what was learned from each one. It's the most honest record of how this actually came together, warts included.

## Setup

```bash
git clone https://github.com/rajeev2004/codebase-rag-agent.git
cd codebase-rag-agent
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

```
GROQ_API_KEY=your_groq_api_key_here
LLM_MODEL=openai/gpt-oss-120b
CHROMA_DB_PATH=./chroma_db_v2
COLLECTION_NAME=your-collection-name
REPO_PATH=/path/to/the/codebase/you/want/to/ask/questions/about
```

Index the target codebase:

```bash
python index_codebase.py
```

Run the API:

```bash
# locally
uvicorn rag_api:app --reload --port 8003

# or via Docker
docker compose up -d
```

Open `index.html` in a browser, or hit the endpoint directly:

```bash
curl -X POST http://127.0.0.1:8003/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "How does user authentication work in this project?", "session_id": "demo"}'
```

## Why these design choices

**Tree-sitter over regex chunking.** Regex-based boundary detection breaks on code style variation. AST parsing finds the real function/route boundaries regardless of formatting.

**Hybrid search over pure embeddings.** Pure semantic search is strong on conceptual questions like "how does X work" but weak on exact-identifier lookups like "what does `functionName` do." BM25 fills that gap.

**Cross-encoder re-ranking.** Bi-encoders, the embedding models used for initial retrieval, score the query and the document independently, which is fast but less precise. A cross-encoder scores them jointly and catches relevance that a plain vector-distance comparison misses.

**Budget-based context trimming instead of a fixed cutoff.** The most relevant chunk doesn't always land in rank 1. Giving every top-5 chunk a shared character budget, rather than cutting by position, avoids starving a genuinely relevant chunk that happened to land in rank 3 or later.

**Strict, literal-term evaluation over subjective grading.** The completeness eval checks for exact identifiers and constants in the generated answer rather than paraphrased correctness, because an LLM can paraphrase around a vague check while still leaving out real content.

## Known limitations

- Chunking currently supports plain JavaScript/JSX only (`tree-sitter-javascript`). TypeScript (`.ts`/`.tsx`) isn't parsed correctly yet.
- The per-IP rate limiter is SQLite-backed and survives restarts, but it isn't multi-worker safe. It would need a shared store, like Redis, at real multi-worker scale.
- CORS is currently open (`allow_origins=["*"]`). Fine for local/demo use, not for a public-facing deployment.
- Retrieval can still lose a ranking race when multiple files implement near-identical logic, such as the same pattern repeated across several similar route files. There's no filename-aware tiebreaker yet for questions that name a specific file.
- Query rewriting varies slightly from run to run, so retrieval results can vary slightly for the same question asked twice.

## Tech stack

Python, FastAPI, LangGraph, ChromaDB, sentence-transformers, cross-encoder (`ms-marco-MiniLM-L-6-v2`), BM25, tree-sitter, Groq (`openai/gpt-oss-120b`), Docker/docker-compose, SQLite

## Project structure

```
index_codebase.py             # AST-based chunking + incremental indexing pipeline
rag_api.py                    # FastAPI app: query rewriting, hybrid retrieval, re-ranking, answer generation
index.html                    # Frontend UI
eval_completeness_collect.py  # Hits the live /ask endpoint per question, saves raw answers
eval_completeness_score.py    # Strict pass/fail scoring against expected-term lists
eval_retrieval.py             # Retrieval-only eval (Hit@5 / MRR)
Dockerfile / docker-compose.yml
requirements.txt
.env.example
PROGRESS.md                   # Full phase-by-phase build log
```

## License

MIT. See [`LICENSE`](./LICENSE).
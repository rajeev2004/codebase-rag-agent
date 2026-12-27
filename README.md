# Codebase RAG Agent

A Retrieval-Augmented Generation (RAG) system that answers natural-language questions about a JavaScript/Express codebase — grounded in the actual source, with cited file paths, not guesses.

Ask it things like *"how does soft delete work for X"* or *"what does `getUserPermissions` do"*, and it retrieves the real, relevant code, re-ranks it for relevance, and has an LLM answer strictly from what was retrieved — including admitting when a route is dead code instead of inventing a plausible-sounding implementation.

Originally built to answer questions about a large internal production backend, then made **repo-agnostic**: point it at any JavaScript/JSX codebase via one environment variable and it indexes and answers questions about that codebase instead.

---

## How it works

```
Question
   │
   ▼
Query Rewriting (LLM) ── resolves conversational references, normalizes phrasing
   │
   ▼
Hybrid Retrieval
   ├── Semantic search (ChromaDB + sentence-transformers)
   └── Keyword search (custom BM25, with camelCase/snake_case-aware tokenizing)
   │
   ▼
Cross-Encoder Re-Ranking ── scores (question, chunk) pairs jointly, not just by vector distance
   │
   ▼
Budget-Based Context Trimming ── gives the top-ranked chunks real context instead of an arbitrary cutoff
   │
   ▼
Answer Generation (LLM) ── grounded strictly in retrieved code, with source file citations
```

Indexing runs separately and incrementally:

```
Source files ── AST-parsed with tree-sitter ── chunked at function/route boundaries
   │
   ▼
Long functions split into overlapping pieces (each independently searchable by name)
   │
   ▼
Content-hash change detection ── only new/changed files get re-chunked and re-embedded
   │
   ▼
ChromaDB (persistent, batched adds)
```

## Features

- **AST-based chunking**, not regex or fixed-line splitting — uses `tree-sitter` to find real function/route boundaries and distinguish logic from plain data declarations
- **Hybrid search** — semantic (embedding) search catches conceptual matches; BM25 keyword search catches exact identifier lookups that embeddings alone can miss
- **Cross-encoder re-ranking** — a second, more precise relevance pass over the combined candidate pool before anything reaches the LLM
- **Conversational memory** — follow-up questions ("what about the other one?") are resolved against conversation history before retrieval
- **Incremental indexing** — re-running the indexer only touches files that actually changed (SHA256 content hashing), not a full re-embed every time
- **Repo-agnostic** — indexing target is a single `REPO_PATH` env var; no hardcoded assumptions about folder layout
- **Production-hardened** — input validation, persistent per-IP rate limiting, structured logging, and graceful fallbacks at every external call (LLM, vector DB, SQLite)
- **Dockerized** — serve-only container, with the vector DB, conversation history, and secrets all mounted in rather than baked into the image
- **Evaluation harnesses included** — a retrieval-hit-rate eval and a stricter answer-completeness eval (checks that specific expected terms actually appear in the generated answer, not just that the right file was retrieved)

## Tested on

This tool was validated end-to-end against **[`hagopj13/node-express-boilerplate`](https://github.com/hagopj13/node-express-boilerplate)** (8k+ stars, plain JavaScript, Express/Mongoose REST API) — a codebase the system had never seen before and shares no structure with its original target. It correctly:

- Indexed the repo cleanly (265 chunks, zero errors)
- Answered a real question about its authentication flow, citing the actual files involved (`auth.service.js`, `user.model.js`, `app.js`, an integration test file)
- Explicitly flagged what it *couldn't* find in the retrieved snippets (e.g. the JWT signing implementation) instead of inventing it

That's the behavior the whole pipeline is designed around: answer only from what was actually retrieved, and say so plainly when something isn't there.

## Build log

This wasn't built in one pass — it went through 21 incremental phases, from a first regex-based chunker up through hybrid search, re-ranking, Docker, and a full evaluation harness. **[`PROGRESS.md`](./PROGRESS.md)** has the complete phase-by-phase log: what was built, real bugs hit along the way (a ChromaDB batch-size crash, a tracking-database race condition, silent error-swallowing that hid an API quota issue as a false "quality regression"), and what was learned from each one. It's the most honest record of how this actually came together, warts included.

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

- **Tree-sitter over regex chunking** — regex-based boundary detection breaks on code style variation; AST parsing finds the real function/route boundaries regardless of formatting.
- **Hybrid search over pure embeddings** — pure semantic search is strong on conceptual questions ("how does X work") but weak on exact-identifier lookups ("what does `functionName` do"); BM25 fills that gap.
- **Cross-encoder re-ranking** — bi-encoders (the embedding models used for initial retrieval) score query and document independently, which is fast but less precise. A cross-encoder scores them jointly, catching relevance a vector-distance comparison misses.
- **Budget-based context trimming, not a fixed cutoff** — the most relevant chunk doesn't always land in rank 1; giving every top-5 chunk a fixed character budget (rather than cutting by position) avoids starving a genuinely relevant chunk that landed in rank 3+.
- **Strict, literal-term evaluation over subjective grading** — the completeness eval checks for exact identifiers/constants in the generated answer, not paraphrased correctness, because an LLM can paraphrase around a vague check while still omitting real content.

## Known limitations

- Chunking currently supports plain JavaScript/JSX only (`tree-sitter-javascript`) — TypeScript (`.ts`/`.tsx`) isn't parsed correctly yet.
- The per-IP rate limiter is SQLite-backed and survives restarts, but isn't multi-worker safe — would need a shared store (e.g. Redis) at real multi-worker scale.
- CORS is currently open (`allow_origins=["*"]`) — fine for local/demo use, not for a public-facing deployment.
- Retrieval can still lose a ranking race when multiple files implement near-identical logic (e.g. the same pattern repeated across several similar route files) — there's no filename-aware tiebreaker yet for questions that name a specific file.
- Query rewriting varies slightly run-to-run, so retrieval results can vary slightly for the same question asked twice.

## Tech stack

Python · FastAPI · LangGraph · ChromaDB · sentence-transformers · cross-encoder (`ms-marco-MiniLM-L-6-v2`) · BM25 · tree-sitter · Groq (`openai/gpt-oss-120b`) · Docker / docker-compose · SQLite

## Project structure

```
index_codebase.py          # AST-based chunking + incremental indexing pipeline
rag_api.py                 # FastAPI app: query rewriting, hybrid retrieval, re-ranking, answer generation
index.html                 # Frontend UI
eval_completeness_collect.py   # Hits the live /ask endpoint per question, saves raw answers
eval_completeness_score.py     # Strict pass/fail scoring against expected-term lists
eval_retrieval.py          # Retrieval-only eval (Hit@5 / MRR)
Dockerfile / docker-compose.yml
requirements.txt
.env.example
PROGRESS.md                 # Full phase-by-phase build log
```

## License

MIT — see [`LICENSE`](./LICENSE).
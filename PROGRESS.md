# Codebase RAG Agent — Progress Log

Building a Retrieval-Augmented Generation (RAG) system to answer questions about a production codebase using semantic search + LLM.

---

## ✅ Phase 1 — Learning Fundamentals (Complete)

- Learned what embeddings are and how they represent meaning as vectors
- Tested `sentence-transformers` (`all-MiniLM-L6-v2` model) — confirmed 384-dimension output
- Manually calculated cosine similarity to understand how semantic matching works
- Learned ChromaDB basics — collections, adding documents, querying
- Understood the difference between vectors (general math term) and embeddings (meaning-specific vectors)

**Files:** `test_embedding.py`, `test_chromadb.py`

---

## ✅ Phase 2 — Code Chunking Strategy (Complete)

- Explored chunking strategies: by file, by fixed lines, by function/route
- Chose function/route-based chunking — respects code's natural logical boundaries
- Built `split_into_chunks()` using regex to detect function/route/export boundaries
- Added indentation check to avoid incorrectly splitting nested functions
- Added comment-pulling logic — comments above functions get included in the right chunk
- Validated on 2 real files (5 chunks and 11 chunks) — both structurally correct

**Files:** `test_chunking.py`

---

## ✅ Phase 3 — Full Indexing Pipeline (Complete)

- Walked through the backend codebase's `src/routes` and `src/logic` folders (102 files)
- Applied chunking to all files → 1151 total chunks generated
- Attached metadata to each chunk: `file_path`, `chunk_index`, unique `id`
- Set up persistent ChromaDB client (`./chroma_db`)
- Batch-embedded and stored all 1151 chunks in one efficient `.add()` call

**Files:** `index_codebase.py`

---

## ✅ Phase 4 — Retrieval Validation (Complete)

- Queried the stored collection with a real question: *"how does soft delete work for activities"*
- Correctly retrieved the 2 most relevant delete-activity routes as top matches
- Confirmed semantic search works — found relevant code by MEANING, not just keyword match

**Files:** `test_retrieval.py`

---

## ✅ Phase 5 — Connect Retrieval to LLM (Complete)

- Build a function that takes a question, retrieves top chunks, and builds a prompt
- Send prompt + retrieved code to Groq LLM
- Get back a natural language answer grounded in real code
- Wrap in LangGraph for proper agent structure

---

## ✅ Phase 6 — API + Web UI (Complete)

- FastAPI backend exposing the RAG agent
- Simple web UI to ask questions and see answers with source file references

---

## ✅ Phase 7 — Tree-sitter Based Chunking (Complete)

- Replaced regex-based chunking with proper AST parsing using `tree-sitter` + `tree-sitter-javascript`
- Built `extract_chunk_treesitter()` — walks the syntax tree, correctly distinguishes real logic (functions) from simple data (imports, arrays, constants), merges consecutive simple declarations, attaches comments precisely
- Fixed edge cases discovered during testing:
  - Multi-declarator lines (e.g. `const x = ..., y = ...`) — now correctly flips to "complex" if ANY declarator is a function
  - Boolean literal values (`true`/`false`) — added to the simple-data whitelist
- Re-indexed routes + logic folders into a new collection (`chroma_db_v2`) → 1815 chunks (vs 1151 with regex) — more precise, granular boundaries
- Increased `n_results` from 3 to 5 in the RAG agent — fixed cases where the correct answer ranked just outside top-3 among semantically similar files (e.g. a specific plan-generation question)
- Verified accuracy on real questions covering entity deletion, booking workflows, and plan-generation features — all returning detailed, correctly-cited, accurate answers

**Files:** `index_codebase.py` (rewritten with tree-sitter), `test_treesitter.py` (prototyping/validation)

### Key learnings
- Tree-sitter parses actual JavaScript grammar (AST) rather than guessing with regex — far more robust across different code styles
- Clarified token limit mechanics: `max_tokens` controls LLM output only; Groq's account-level TPM rate limit covers input+output combined — this is why chunk truncation (`[:800]`) was necessary
- Confirmed embedding model weights load once per process (at server/script startup), not per-request — efficient by design

---

## ✅ Phase 8 — Expanded Backend Coverage (Complete)

- Expanded `TARGET_FOLDERS` to include: `common`, `middleware`, `partners`, `cron`, `migrations` (in addition to `routes` and `logic`)
- Re-indexed into a new collection (`full-backend` in `chroma_db_v2`) → 2283 total chunks (up from 1815)
- Confirmed migrations folder correctly indexed and retrievable (e.g. a specific table-creation migration file found via debug queries)

### ⚠️ Known Limitation — Phrasing sensitivity in semantic search

Discovered that the SAME underlying question, phrased differently, can retrieve significantly different (and sometimes worse) results:
- Short/keyword query: `"records table columns schema"` → correctly ranked the actual table-creation migration file at position 3
- Longer/conversational query: `"what are all the columns in the records table schema"` → the SAME file dropped out of top-10 entirely

This is an inherent characteristic of embedding-based semantic search — longer, natural-language phrasing can dilute the question's embedding, shifting which chunks rank closest. Not a bug in the chunking or retrieval logic itself, but a genuine limitation of the current approach.

**Future improvement — Query Rewriting/Transformation:**
Before searching ChromaDB, use the LLM to rewrite the user's natural-language question into a shorter, more keyword-focused search query first, then use THAT rewritten query for retrieval. This is a well-known RAG technique ("query transformation") that would make retrieval more robust to phrasing variation, at the cost of an extra LLM call (slightly slower, more tokens per request). Planned as a future enhancement.

**Files:** `index_codebase.py` (updated TARGET_FOLDERS + collection name)

---

## ✅ Phase 9 — Conversational Memory with Query Rewriting (Complete)

- Added `conversation_history` SQLite table (`session_id`, `question`, `answer`, `timestamp`) to persist conversation context
- Added `session_id` to frontend (generated per page load via `Date.now()`) and backend request model
- Built query rewriting step inside `retrieve_chunk` — uses conversation history + new question to produce a standalone, keyword-focused search query BEFORE retrieval. This resolves the Phase 8 "phrasing sensitivity" limitation AND solves the "dangling reference" problem for follow-up questions
- Updated `generate_answer` to include formatted conversation history in its final prompt, so answers stay contextually coherent across turns
- History is fetched in the API route (outside the LangGraph, before invoking) and passed into agent state as part of the initial invoke; new Q&A pairs are saved back to SQLite after each response
- Tested successfully:
  - Q1: "how does soft delete work for activities?" → correctly identified as a hard delete
  - Q2: a follow-up question naming a different entity → correctly understood the dangling reference, rewrote it into a standalone query, retrieved the correct file for that entity, and gave a coherent answer consistent with Q1's reasoning

**Files:** `rag_api.py` (added memory/rewriting logic), `index.html` (added `session_id` to requests)

### Key learnings
- Query rewriting solves two problems at once: resolving conversational references AND normalizing phrasing for more consistent retrieval
- Kept SQLite reads/writes OUTSIDE the LangGraph (in the API route), consistent with how history is saved — cleaner separation than adding a dedicated "fetch_history" node
- `session_id` (identifies an ongoing conversation) is a fundamentally different concept from `thread_id`-style caching (matching on identical repeatable inputs) — free-form questions can't be reliably deduplicated the same way structured quiz inputs can

---

## ✅ Phase 10 — Production Hardening: Config & Logging (Complete)

- Moved all hardcoded config (API keys, model names, paths, collection names) to `.env`
- Created `.env.example` for documentation, added `.env` to `.gitignore`
- Replaced `print()` statements with proper `logging` module (INFO/WARNING levels, timestamped output via `logging.basicConfig()`)
- Discovered Groq API rate limiting (429) happens in real usage — confirmed `langchain-groq`'s built-in retry logic handles it automatically

**Files:** `rag_api.py`, `index_codebase.py`, `.env`, `.env.example`

### Key learnings
- `os.getenv()` and `os.environ.get()` are functionally identical
- `logging.basicConfig()` configures the root logger, which third-party libraries (httpx, sentence-transformers) also report through — explains why external library logs (e.g. Groq HTTP requests) appear alongside application logs
- `logging.getLogger(__name__)` names the logger after the current module, using Python's built-in `__name__` variable

---

## ✅ Phase 11 — Production Hardening: Error Handling & Retry Resilience (Complete)

- Wrapped every external call (LLM invocations, ChromaDB queries, SQLite operations) in try/except blocks
- Each failure point has a sensible fallback: query rewriting failure → use original question; retrieval failure → empty chunks; generation failure → user-friendly error message; history fetch/save failures → logged but don't block the user from getting an answer
- Separated fetch/save history into independent try/except blocks so a save failure never discards an already-generated answer
- Added a warning log when the LLM itself determines retrieved code isn't relevant (a semantic check complementing the earlier mechanical distance threshold)

**Files:** `rag_api.py`

### Key learnings
- Python does not have block-scoping like JavaScript — variables assigned inside `try`/`except`/`if` blocks remain accessible afterward, as long as one branch always executes
- Two complementary safety nets exist for irrelevant questions: a mechanical distance threshold (fast, catches extreme mismatches) and LLM-based semantic judgment (catches subtler mismatches the threshold misses)

---

## ✅ Phase 12 — Incremental Re-Indexing (Complete)

- Built a content-hash-based change detection system to avoid full re-indexing on every run
- Added `file_index_tracking` SQLite table (`file_path` PRIMARY KEY, `content_hash`, `last_indexed`)
- On each indexing run: compute SHA256 hash of each file's content, compare against stored hash
  - Unchanged files → skipped entirely (no re-chunking, no re-embedding)
  - Changed files → old chunks deleted from ChromaDB (via `file_path` metadata filter), file re-chunked and re-embedded, tracking table updated
  - New files → chunked, embedded, and added to tracking table
  - Deleted files (tracked previously but no longer found on disk) → chunks removed from ChromaDB, tracking row deleted
- Switched from `create_collection` to `get_or_create_collection` to support repeated runs against the same collection
- Guarded the final `collection.add()` call against empty chunk lists (ChromaDB rejects empty add requests)
- Verified end-to-end: fresh index (2294 chunks) → re-run unchanged (0 chunks, all skipped) → edit one file → re-run (5 chunks, only the changed file reprocessed, tracking table correctly updated without being wiped)

**Files:** `index_codebase.py` (rewritten with incremental logic), `indexing_tracker.db` (new tracking database, gitignored)

### Key learnings / bugs debugged
- `fetchall()` on a single-column query returns a list of tuples, not plain values — must extract with `row[0]`, otherwise string comparisons silently fail (caused the entire tracking table to be wiped on the second run)
- Deleted-file detection logic must iterate over *previously tracked* files checking against the *current* file list — not the reverse (which instead finds newly added files)
- Metadata filter key names must match exactly (`file_path` vs `file_paths` typo caused a silent no-op delete)
- Python does not have block scoping — but SQLite tuple-vs-string mismatches are a much easier trap to fall into when reading query results

---

## ✅ Phase 13 — Cross-Encoder Re-Ranking (Complete)

- Widened initial ChromaDB retrieval from 5 to 10 candidates
- Added a dedicated re-ranking step using `cross-encoder/ms-marco-MiniLM-L-6-v2` (via `sentence-transformers`) — a model purpose-built for scoring (query, document) pairs jointly, more precise than comparing separately-computed embedding vectors
- New `rerank_chunks` node inserted between `retrieve_chunk` and `generate_answer`: builds (question, chunk) pairs, scores them with the cross-encoder, sorts by score, keeps top 5
- Removed premature source deduplication from `retrieve_chunk` (was breaking the parallel chunks/sources/scores alignment needed for `zip()`-based sorting) — deduplication now happens after re-ranking finalizes the top 5
- Verified empirically with before/after logging: for a specific feature-generation question, the correct supporting file moved from rank 7 (by raw embedding distance) to rank 2 (after re-ranking) — concrete proof the cross-encoder performs genuine, independent relevance judgment rather than passing through ChromaDB's original order
- Fixed a model deprecation issue along the way — `qwen/qwen3.6-27b` was retired by Groq; switched to `openai/gpt-oss-120b` (also free tier)

**Files:** `rag_api.py`

### Key learnings
- Bi-encoders (embedding models) encode query and document separately, then compare vectors — fast, enables pre-computation, but less precise
- Cross-encoders process query and document together in one pass — slower (can't pre-compute), but more accurate at judging relevance — the standard "retrieve wide with bi-encoder, re-rank narrow with cross-encoder" pattern used in production RAG systems
- `CrossEncoder.predict(pairs)` returns raw scores in the SAME order as input — it does not sort; sorting is the caller's responsibility (via `zip()` + `sorted(..., key=lambda x: x[2], reverse=True)`)
- Cross-encoder scores are unbounded logits (can be negative) — only relative ranking matters, not absolute thresholds

---

## ✅ Phase 14 — Hybrid Search (Semantic + Keyword/BM25) (Complete)

- Added BM25 keyword search alongside existing ChromaDB semantic search, addressing the weakness that pure embedding search can be imprecise for exact identifier lookups (specific function/table/variable names)
- Built a custom code-aware tokenizer: regex-based word extraction, stop-word removal, and camelCase/snake_case splitting (e.g. a camelCase identifier → its constituent words) — validated empirically that naive `.split()` tokenization fails to match multi-word identifiers, and that stop words can cause false-positive matches
- BM25 index built once at server startup by pulling all chunks from ChromaDB via `collection.get()` — kept in sync automatically since it's rebuilt from whatever ChromaDB currently holds, no separate persistence needed
- New `bm25_search()` helper function (not a graph node) mirrors the existing re-ranking sort pattern (zip + sorted by score descending)
- `retrieve_chunk` now combines semantic (top 10) and keyword (top 10) results, deduplicated via a dict keyed by the full formatted chunk string, before passing the combined pool to the existing (unchanged) `rerank_chunks` node
- Verified with a real test case: a question naming a specific internal function by its exact identifier — correctly retrieved that function via keyword matching and produced a comprehensive, accurate answer

**Files:** `rag_api.py`

### Key learnings
- BM25 measures keyword overlap, not meaning — complementary to embeddings, which measure semantic similarity but can be imprecise on exact terms
- Tokenization is used only internally for BM25's scoring math; the actual returned content remains the original untokenized text throughout
- Scoring conventions differ by system: ChromaDB distance (lower = better) vs. cross-encoder/BM25 scores (higher = better) — both correctly handled in this codebase via `reverse=True` sorting where appropriate
- Deduplication by exact chunk-string match is reliable here specifically because both retrieval paths (ChromaDB `.query()` and `.get()`) pull from the same underlying stored text with identical truncation applied

---

## ✅ Phase 15 — Retrieval Hardening & Answer Context (Complete)

- Reworked `retrieve_chunk` so the two retrieval paths are independent: a failed or distant semantic search no longer blocks keyword search. The 0.9 distance gate now only discards the semantic results, and the request ends empty only if both paths return nothing.
- `bm25_search` now drops zero-score chunks. Before, a query with no keyword match returned arbitrary chunks in corpus order, and those flowed into the re-ranker.
- Used `try/except/else` so the code that depends on the ChromaDB response runs only when the query succeeded.
- Fixed a casing bug: the rewritten query was lowercased before keyword search, which destroyed the camelCase split in the tokenizer, so identifier queries could not match. Lowercasing now happens only inside `tokenize`.
- Chunks are no longer cut at 800 characters during retrieval. The cross-encoder scores only the first part of each chunk (`RERANK_CHARS`), and after re-ranking the two best chunks keep much more context (`TOP_CHARS`) than the other three (`REST_CHARS`). This fixed answers that stopped halfway through long functions.
- Prompt changes: the query-rewrite step may only use terms from the question or history (it was inventing identifiers), and the answer step must not write pseudo-code or invent function names.
- Added log lines for the rewritten query, per-path result counts (`semantic=… keyword=… merged=…`) and the top re-rank score.
- Fixed two small bugs: conversation history was reaching the LLM newest-first (now reversed), and the "no relevant code" warning never fired because the string comparison was case- and punctuation-sensitive.

**Files:** `rag_api.py`

### Key learnings
- Cleaning steps must run in the right order: anything that depends on capitalization (camelCase splitting) has to run before lowercasing.
- The distance gate rarely fires. Best distances were about 0.40-0.47 for real questions, 0.59 for an off-topic one, and 0.75 for gibberish, all under 0.9. The LLM's own "couldn't find relevant code" check does the real rejecting.
- Tried a score-based gate on the cross-encoder and dropped it: some answerable questions scored lower than off-topic ones, so no threshold separates them.
- A chunk is cut differently at each stage: a short copy is used for scoring, and the full chunk (trimmed by position) goes to the LLM. This replaced the fixed 800-character cut mentioned in Phase 7.
- `else` after `try/except` runs only if the `try` raised nothing.
- Replaced position-based trimming (`TOP_CHARS`/`REST_CHARS`) with budget-based trimming (`PER_CHUNK_CAP`, `TOTAL_BUDGET`): walks chunks in ranked order and gives each up to `PER_CHUNK_CAP` characters until `TOTAL_BUDGET` is used up, so the top-ranked chunk gets real context regardless of which position it lands in.

### ⚠️ Known limitations / next steps
- Trimming is now by a shared character budget across the top 5 chunks (3000 per chunk, 10000 total) rather than a fixed position. Verified this fixed a case where the most relevant chunk landed in slot 3+ and was previously capped at 800 characters regardless of relevance.
- Very long functions are still cut off. Plan: split long functions at indexing time into overlapping pieces.
- The query rewrite varies from run to run, so retrieval varies too.
- BM25 is built at server startup, so it goes stale if indexing runs while the server is up. Restart after re-indexing.
- Off-topic questions still send 5 irrelevant chunks to the LLM before it refuses.

---

## ✅ Phase 16 — Input Validation & Rate Limiting (Complete)

- Request model uses Pydantic `Field` limits (question 1-500 characters, session id 1-64). FastAPI rejects violations with a 422 before the route runs.
- Added an explicit check for whitespace-only questions (400), since a minimum length counts spaces.
- Added a per-IP sliding-window rate limiter (10 requests per 60 seconds, 429 on excess), using a dictionary of timestamp deques. The checks run before any history lookup or LLM call, so rejected requests cost nothing and write nothing to history.
- Frontend: `maxlength` on the input, `response.ok` handling that shows the server's message, a `finally` block that always re-enables the button, and hiding of the empty sources box.
- Tested: empty, whitespace-only and over-length questions gave 422, 400 and 422. Eleven rapid requests gave ten 200s and one 429, and the history table grew by exactly 10 rows.

**Files:** `rag_api.py`, `index.html`

### Key learnings
- Pydantic validation is automatic: the type hint on the route parameter triggers it on every request, and the route body never runs for a rejected request.
- A 422 `detail` is a list of errors, while a raised `HTTPException` gives a plain string, so the frontend must handle both.
- Rate-limit checks must sit above any `try/except Exception`, or the handler would swallow the `HTTPException`.
- The limiter keys on IP and not session id, because a caller can generate a new session id on every request.

### ⚠️ Known limitations / next steps
- Counters live in one process's memory. They reset on restart and aren't shared between workers. Behind a reverse proxy, the client IP must come from `X-Forwarded-For`.
- CORS is still open (`*`) and the frontend still calls a hardcoded local address.
- Next: Docker and deployment.
---

## ✅ Phase 17 — Containerization with Docker (Complete)

- Added `HF_HUB_OFFLINE=1` at the very top of `rag_api.py`, set before any model-loading imports, to stop `sentence-transformers`/`huggingface_hub` from making redundant network checks against HuggingFace on every startup, since model weights are already cached/baked in. This also sped up local `--reload` restarts.
- Wrote `requirements.txt` via `pip freeze`, manually trimming `tree-sitter`/`tree-sitter-javascript` (only needed by `index_codebase.py`, which never runs inside the container).
- Wrote a `Dockerfile`: starts from `python:3.11-slim`, installs the CPU-only build of `torch` explicitly via PyTorch's own index URL (to avoid accidentally pulling the much larger GPU build), installs the rest of `requirements.txt`, then pre-downloads both model weights (embedding + cross-encoder) during the build itself so they're baked into the image and never need to be fetched at container startup.
- Decided the container is serve-only: it never indexes, and never has access to the actual source codebase being indexed. Only `rag_api.py` is copied in.
- Kept three things deliberately OUTSIDE the image, supplied at container-start time instead: `.env` secrets (via `--env-file`/`env_file`), the ChromaDB folder, and the SQLite conversation-history file — both mounted as volumes, so the database and conversation history persist across container restarts rather than living only in the container's own throwaway filesystem.
- Wrote `docker-compose.yml` to replace a long manual `docker run` command with one reproducible file (`docker compose up` / `docker compose down`).
- Verified end-to-end: the full pipeline (query rewriting, hybrid search, re-ranking, budget-based trimming, Groq calls) runs correctly inside the container and produces answers identical in quality to local runs; confirmed via a direct SQLite query that conversation history genuinely persists to the host machine's real disk through the volume mount, not just inside the container.
- Hit and resolved a `docker` group permission issue (worked around with `sudo` for now, proper fix — full logout/login — deferred); hit and fixed a strict-parsing failure in `--env-file` caused by a stray malformed line in `.env` that `python-dotenv` had been silently warning about (and we'd been ignoring) for weeks.

**Files:** `rag_api.py` (added `HF_HUB_OFFLINE`), `requirements.txt`, `Dockerfile`, `docker-compose.yml`

### Key learnings
- An image is a frozen, built package; a container is one running instance of it — the same image can be used to start many independent containers, and stopping/removing a container never affects the image it came from (though a container must be removed before its image can be).
- Docker's layer caching means a Dockerfile's instructions are each checked for change individually — editing only `rag_api.py` triggers a near-instant rebuild (one line re-copied), while changing `requirements.txt` forces every step after it to re-run. This is why dependency installation is ordered before application code in the Dockerfile.
- A container's own filesystem is wiped every time it stops; a mounted volume is the mechanism for making specific data survive by redirecting reads/writes to a real path on the host machine's disk instead.
- Inside a container, a server must bind to `0.0.0.0`, not `127.0.0.1` — a request from the host machine, even though it's physically the same computer, arrives at the container from "outside" its isolated network, and `127.0.0.1` would reject it as not originating from the container itself.
- SQLite volumes are inherently per-machine: two different people each running this via Docker Compose get two completely separate, unsynced `rag_memory.db` files — appropriate here, since conversation history is meant to be personal and session-scoped, unlike the shared/reference `chroma_db_v2` data.

### ⚠️ Known limitations / next steps
- Still requires `sudo` for Docker commands due to an unresolved group-membership issue in the current shell environment.
- `index.html` still has a hardcoded `127.0.0.1:8003` address — not yet configurable for any deployment beyond "same machine as the browser."
- The in-memory rate limiter still resets on every container restart and would under-limit across multiple worker processes — needs a shared store (e.g. Redis) before any real multi-worker or always-on deployment.
- No image has been pushed to a registry (e.g. Docker Hub) yet — currently, running this requires building locally from the Dockerfile.
- Not yet deployed anywhere beyond the local machine.

---

## ✅ Phase 18 — Chunk Splitting for Long Functions (Complete)

- Long functions (previously stored as ONE giant chunk, regardless of length) now get split into multiple smaller, overlapping pieces during indexing, so no single chunk is ever too large for the LLM to see in full.
- Added `split_long_chunks()` in `index_codebase.py`: any chunk over `CHUNK_SPLIT_THRESHOLD` (2000 chars) gets divided into `SPLIT_PIECE_SIZE` (1500 char) pieces, with `SPLIT_OVERLAP` (300 chars) shared between consecutive pieces so logic isn't severed at a split boundary.
- Discovered and fixed a critical follow-on bug: continuation pieces (everything after the first piece of a split function) don't contain the function's own name anywhere in their text, making them effectively invisible to both semantic search and BM25 for a query like "what does X do" — only the piece containing the declaration would ever get retrieved.
- Fixed by prefixing every continuation piece with a `// continuation of: <declaration line>` header, extracted by skipping past any leading comment lines and taking the first 150 characters of genuine code — making every piece of a long function independently searchable by name.
- Verified with a full re-index (5310 chunks, same count before/after the header change, confirming only the TEXT of continuation pieces changed, not the split logic itself) and a live before/after comparison on one particularly long function: the answer went from describing roughly half the function (cutting off partway through the logic) to describing the complete implementation end-to-end, including a section never described by any previous answer.

**Files:** `index_codebase.py` (added `split_long_chunks`), `rag_api.py` (temporary diagnostic logging, later trimmed)

### Key learnings
- Splitting a long chunk into pieces is only half the fix — each piece also needs enough independent context to be *findable*, since a retrieval system can't match something it can't see distinguishing information for.
- A regex-based name search risks picking up an inner/nested function instead of the outer one; a safer heuristic is to search only within the first several lines of the ORIGINAL (pre-split) chunk, since tree-sitter's own chunk boundaries guarantee the outer declaration sits at the very start.
- Docker's build cache can occasionally fail to detect a changed file (observed directly: a `down`/`up` cycle ran the OLD code even after editing `rag_api.py`), confirmed via `docker exec ... grep` against the running container's own copy of the file; `docker compose build --no-cache` is the reliable fallback when this is suspected.
- A chunking-logic change (not a source-file change) requires a full wipe of both `indexing_tracker.db` and `chroma_db_v2`, since the incremental re-indexer only detects changes to the SOURCE file's content hash, not changes to the indexing code itself.

### ⚠️ Known limitations / next steps
- The header-extraction heuristic assumes a function's leading comment block is under ~10 lines; an unusually long comment block could still cause the wrong text to be used as the header (would fall back gracefully to whatever text follows, including comments, rather than crashing).

---

## ✅ Phase 19 — Frontend Config & Persistent Rate Limiting (Complete)

- `index.html`: replaced the hardcoded `'http://127.0.0.1:8003/ask'` inside the `fetch()` call with a single `API_BASE_URL` constant declared at the top of the script, used via a template literal (`` `${API_BASE_URL}/ask` ``). Changing where the frontend points now means editing one line in one obvious place instead of hunting through the file.
- Replaced the in-memory rate limiter (`defaultdict(deque)`, reset on every restart) with a SQLite-backed one, reusing the existing `rag_memory.db` connection. Added a `rate_limit_log` table (`client_ip`, `request_time`); `is_rate_limited` now deletes rows older than `RATE_WINDOW` for that IP, counts what remains, blocks if at `RATE_LIMIT`, otherwise inserts the current request's timestamp and allows it.
- Verified the fix is genuine, not coincidental: burned through the limit (ten 200s, then a 429) on a session id, then immediately ran `docker compose down` + `docker compose up -d` and repeated the same request within the same rate window. It was still blocked with a 429 — proof the state survived a full container restart, which the old in-memory version could never do.
- Hit the same build-cache miss from Phase 18 again (`down`/`up` ran the old code despite the edit); confirmed via `docker exec ... grep` and resolved with `docker compose build --no-cache` before testing.

**Files:** `rag_api.py` (SQLite-backed `is_rate_limited`, new `rate_limit_log` table, removed `defaultdict`/`deque`), `index.html` (`API_BASE_URL` constant)

### Key learnings
- A first persistence test that returns the expected result isn't automatically proof of the fix — if enough time has passed since the burst of requests, the rate window may have expired naturally regardless of whether state survived a restart. The real test needs the restart and the follow-up request to both happen within the original window.
- Editing a file that lives under a `volumes:` mount (`chroma_db_v2`, `rag_memory.db`) never requires a rebuild — the container reads the same real file on the host disk either way. Editing a file that gets `COPY`'d into the image (`rag_api.py`) always does, since the container's copy is frozen at whatever the file looked like at build time.
- `--no-cache` only forces the image build to redo every instruction from scratch; it has no effect on mounted volumes, since those are attached at `docker compose up` time, entirely separate from the build process.

### ⚠️ Known limitations / next steps
- Still single-worker: this fix solves the restart problem but not the multi-worker problem, since separate `uvicorn` workers would each open their own SQLite connection. Not an issue at the current single-worker scale; would need Redis (or similar) if ever scaled to multiple workers.
- The `docker` group permission issue from Phase 17 is still unresolved — every Docker command still needs `sudo`.
- `CORS` is still open (`allow_origins=["*"]`).
- No image pushed to a registry yet; not deployed beyond the local machine.

---

## ✅ Phase 20 — Evaluation Harness & Frontend Redesign (Complete)

### Part A — extended the existing retrieval eval (`eval_retrieval.py`)
- Re-ran the October retrieval eval (unchanged script) against the current system, after all the chunk-splitting and budget-trimming work. `hybrid_reranked` now scores Hit@5=1.00, MRR=0.81 across all 22 answerable questions — up from the October baseline, with `semantic`-only still the weakest path on exact-identifier and two-file questions, exactly as expected.

### Part B — new answer-completeness eval (`eval_completeness.json`, `eval_completeness_collect.py`, `eval_completeness_score.py`)
- Retrieval hit-rate alone can't catch the kind of bug Phase 18 fixed: a file can be correctly retrieved while the final answer still omits a continuation piece's content. Built a second eval that checks the actual rendered `/ask` answer text for specific literal tokens (`must_mention`), not just whether the right file showed up.
- Wrote 47 new questions (own domain knowledge, covering routes, logic, migrations, and several "dead code" / "trick" questions) with per-question `must_mention` lists — reviewed each term and dropped or replaced natural-language paraphrases (e.g. `"round-robin"`, `"least recently assigned"`) in favor of literal identifiers, constants, and exact strings, since an LLM paraphrases freely and a phrase-based check would fail on genuinely correct answers.
- `eval_completeness_collect.py` hits the live `/ask` endpoint per question (a fresh `session_id` each time, so questions don't contaminate each other's conversation history) and saves raw answers; `eval_completeness_score.py` does a strict pass/fail per question (all `must_mention` terms present, substring + case-insensitive) and reports per-question hit counts plus a headline pass rate.
- First full run: 25/47 (53%) fully passed. Investigating the failures surfaced two distinct root causes, neither a RAG quality bug:
  - Several `0/N` (complete-miss) results were Groq **429s** — confirmed directly from `docker logs` after adding the actual exception text to the `generate_answer` except block (previously logged only `"LLM did not produced the result"` with no detail, same class of silent-error bug fixed before in Phase 13).
  - The first 429s looked like a per-minute burst limit; a second, slower-paced re-run instead surfaced Groq's **daily token quota** (`tokens per day (TPD): Limit 200000`) — a ceiling completely separate from the app's own per-IP rate limiter, and one that a single 47-question run (2 LLM calls each) can exhaust on the free tier.
  - Re-tested one specific function in isolation once Groq had capacity again: produced a complete, accurate answer correctly mentioning all three `must_mention` terms, confirming the original `0/3` was an infrastructure artifact, not a regression in chunk-splitting or retrieval.
- Decided not to force a clean single-sitting re-run of all 47 on the free tier; evaluation is continuing across multiple sessions instead, to stay under the daily quota.

### Part C — frontend redesign (`index.html`)
- Replaced the plain dark-UI styling with a deliberately designed look (see `/mnt/skills/public/frontend-design` process: concept, palette, type, layout, then a review pass against known generic-AI-UI tells before writing code), while leaving every functional line untouched: `API_BASE_URL`, `session_id` generation, the `/ask` POST body, reading `response.json()` before checking `response.ok`, 422/400/429 handling, `marked.parse()`, and the button disable/`finally` pattern are all byte-for-byte the same logic as before.
- Concept: a "casefile" framing grounded in what the system actually does (retrieve evidence, cite sources) — the LLM's answer renders under a "Finding" heading, sources render as a numbered "Exhibits" list, both using a serif display face reserved for section labels, with a monospace face for everything functional (input, answer prose, code). Code blocks in the answer get an inset paper-toned background to visually separate "quoted from the source" from the model's own prose around it.
- Added a `PROJECT_NAME` constant (so the wordmark can be swapped for a different codebase this tool is pointed at later) and a time-of-day greeting function that replaces the static tagline with one of two rotating lines per 7 time-of-day buckets.

**Files:** `index.html` (full visual redesign + `PROJECT_NAME`/greeting), `rag_api.py` (added the actual exception text to the `generate_answer` log line), `eval_completeness.json` (new, gitignored — domain-specific questions), `eval_completeness_collect.py` (new), `eval_completeness_score.py` (new)

### Key learnings
- A `must_mention` check needs to test for things an LLM can't easily paraphrase around — exact identifiers, constants, literal strings, specific numbers — not descriptions of what the code does in the question-writer's own words, or the check just measures word choice instead of completeness.
- A strict pass/fail (every required term present) is more honest than an averaged partial-credit score; a near-miss is still a real gap, and softening the bar to "mostly right" would hide exactly the kind of incomplete-answer bug this eval exists to catch.
- A low eval score isn't automatically a quality regression — it can be an infrastructure artifact (an API provider's own rate or quota limit), and the fix for the eval's own "is this the right explanation" question was the same discipline used throughout this project: get the actual underlying error text before concluding anything, rather than accepting a generic failure message at face value.
- Two genuinely different caps exist on Groq's free tier — a short per-minute burst limit and a separate, much more constraining daily token quota — and a batch eval's pacing needs to account for both, not just the one the app's own rate limiter was modeled after.

### ⚠️ Known limitations / next steps
- `eval_completeness.json` has 6 questions with only a single `must_mention` term — a weak test on its own; flagged for strengthening with a second literal token per question when picking this back up.
- The full 47-question completeness eval hasn't completed a clean, quota-unaffected run yet; the 53% first-pass number should not be quoted without the context that several failures are confirmed Groq capacity artifacts, not RAG bugs.
- Docker group permission issue (Phase 17) and open CORS (`allow_origins=["*"]`) are both still unresolved.

---

## ✅ Phase 21 — Completeness Eval: Clean Run & Root-Cause Analysis (Complete)

- Re-ran the full 47-question completeness eval after Groq's daily quota reset. This run completed with zero `status_code` errors and zero fallback-text answers — the first fully quota-clean execution of the eval.
- Scored **24/47 (51%)** on strict pass/fail.
- Rather than taking the aggregate number at face value, individually investigated every complete-miss (`0/N`) result instead of lumping them in with partial near-misses:
  - **A specific webhook-logging function** — genuine retrieval miss. The model found the migration schema and the function's call sites, but never retrieved the function's own implementation (its internal helper functions never surfaced).
  - **One specific route handler** — confirmed via direct `grep` against the real source that the route handler is a genuinely empty `try` block. The RAG answer correctly identified this and reported it as dead/placeholder code instead of inventing a plausible-sounding implementation. The eval's `must_mention` term (the expected function name) doesn't exist anywhere in this route — this is a bad eval question, not a RAG failure.
  - **A mobile-app authentication route** — confirmed via `indexing_tracker.db` that the file was indexed (content hash present, `last_indexed` 2026-11-09). This is a genuine ranking miss, not a missing-index problem: the file's authentication-flow chunk lost the retrieval/re-rank race against near-duplicate flows already implemented elsewhere in the codebase.
- Adjusting for the one bad eval question, the **true pass rate is 25/47 (53%)**.

**Files reviewed this session:** `eval_completeness_results.json`, `eval_completeness_scored.json` (no code changes yet — `eval_completeness.json`'s bad question still needs fixing)

### Key learnings
- A `0/N` miss deserves individual investigation before being counted as a RAG failure — it can be a genuine retrieval gap, or the eval question itself can be expecting something that doesn't exist in the real code (as with the dead-code stub route).
- A file appearing in `indexing_tracker.db` only proves it was chunked and embedded at some point — it says nothing about whether its chunks actually rank in the top 5 for a given query. "Was it indexed" and "did it get retrieved for this specific question" are two different failure points, and need two different checks (SQLite tracker lookup vs. inspecting the raw answer/sources).
- Questions that ask "does X go through file Y specifically" are harder for a pure content-based hybrid retriever than questions asking "what does X do" — when multiple files implement near-identical logic (three near-identical authentication flows implemented separately across different parts of the codebase), there's no filename-aware signal to break the tie, so content similarity alone can let a correctly-indexed file's chunk lose the ranking race.
- A model that honestly reports dead/stub code instead of hallucinating a plausible implementation is doing the right thing — the eval's `must_mention` check has to match what the real code can actually produce, not what the question author assumed was there when writing the test.

### ⚠️ Known limitations / next steps
- Fix `eval_completeness.json`'s dead-stub-route question — replace the expected function-name term with one that matches the real (empty-stub) code, or drop the question.
- The webhook-function retrieval miss and the authentication-route ranking miss remain open, confirmed-real gaps — not yet fixed. Possible future directions: a lightweight filename-match bonus when a question explicitly names a file path, or widening `n_results` specifically for file-targeted questions.
- Docker group permission issue (Phase 17) and open CORS (`allow_origins=["*"]`) remain unresolved.
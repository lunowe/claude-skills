# Glossa internals & how to extend it

Everything here is **implementation behind the contract** — it can change. The
contract (API, 5-object model, bucket layout, webhook signature) is what's stable.
Always pair an internals change with the matching reference + test update
(`SKILL.md` § Keeping this skill accurate).

## App wiring — `glossa/main.py`

Module-level `app = FastAPI(...)`. `ActivityMiddleware` is added first, then every
router is included with `dependencies=[Depends(get_auth_context)]` (so auth runs
per request); the `auth` and `dashboard` routers are mounted without it. The
`lifespan` builds `app.state.settings = get_settings()`, `app.state.storage =
MinioStorageBackend(settings)`, calls `ensure_bucket()`, and registers OAuth
strategies. Handlers reach shared state via `request.app.state.{settings,storage}`.

## Pluggable interfaces

### StorageBackend — `glossa/storage/base.py`
Paths are **relative to the space root** (`schema.md`, `pages/entities/…`). All
async; implement these to add a backend (`MinioStorageBackend`,
`InMemoryStorageBackend` exist):

- `ensure_bucket() -> None` — idempotent create.
- `init_space(space_id, schema_markdown=None) -> None` — seed `schema.md`/`index.md`/`log.md`
  from the shared constants in `glossa/storage/defaults.py` (`DEFAULT_SCHEMA` —
  the rich operating contract — / `DEFAULT_INDEX` / `DEFAULT_LOG`); both the MinIO
  and in-memory backends use them, so a fresh space looks the same everywhere.
- `read_page(space_id, path) -> str` — `""` if absent (not an error).
- `write_page(space_id, path, content) -> None` — create/overwrite (UTF-8, `text/markdown`).
- `delete_page(space_id, path) -> None` — idempotent.
- `list_pages(space_id, prefix="pages/") -> list[str]` — recursive, relative paths.
- `write_asset(space_id, path, data: bytes, content_type) -> None` — store raw
  binary (uploaded documents) under `assets/…`, outside the `pages/` markdown
  namespace so they never surface in `list_pages`.
- `read_asset(space_id, path) -> bytes` — raises `FileNotFoundError` if absent.

To add (e.g. local FS or raw S3): subclass `StorageBackend`, implement all eight,
and swap the construction in `main.py`'s lifespan (or make it settings-driven).

### Model layer (Pydantic AI) — `glossa/llm/models.py`
All inference runs through **Pydantic AI**. Agents are defined once at module level
with no model; the per-space model + settings are passed at `agent.run(...)`.

- **`build_model(space, settings) -> pydantic_ai.models.Model`** — resolution:
  `provider = cfg.provider or settings.default_llm_provider`. `anthropic` →
  `AnthropicModel` + `AnthropicProvider(api_key[, base_url])` (**requires** a key —
  `GLOSSA_ANTHROPIC_API_KEY` or `api_key_ref`, else `ValueError`). Anything else is
  the OpenAI family → `OpenAIChatModel` + `OpenAIProvider(base_url, api_key)`, with
  `base_url = cfg.base_url or settings.default_llm_endpoint` and a placeholder key
  when none is configured (OpenAI-compatible servers usually ignore it). There is
  **no** legacy `mode`/`endpoint` path — `LLMMode` was removed. `api_key_ref`
  resolves `"env:VAR"` → env, else literal, else `settings.default_llm_api_key`.
- **`model_settings_for(space, settings, *, temperature)`** — per-call settings.
  OpenAI family: `{temperature}`. Anthropic: omits sampling params, sets
  `max_tokens` (`GLOSSA_ANTHROPIC_MAX_TOKENS`) + `anthropic_cache_instructions`,
  and — when `GLOSSA_ANTHROPIC_ENABLE_THINKING` — adaptive `thinking` +
  `anthropic_effort` (`GLOSSA_ANTHROPIC_EFFORT`).
- **`resolve_provider` / `resolve_model_name`** — provider string (for usage mapping)
  and bare model name (for `glossa.pricing` billing attribution).
- **`usage_to_dict(run_usage, *, provider)`** — maps Pydantic AI `RunUsage` →
  `{input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens}`
  for `record_usage`. Provider-aware: subtracts cache reads from `input_tokens` for
  the OpenAI family (which folds them in), so cached tokens aren't double-billed;
  Anthropic already reports input as uncached.

To add a provider: extend the `build_model` registry and install the matching
`pydantic-ai-slim` extra.

## Ingest pipeline — `glossa/ingest/`

`enqueue_ingest(*, space_id, source_id, app) -> Job` persists `Job(kind=ingest,
status=queued)` and launches `asyncio.create_task(_run_ingest_safely(...))` (tracked
via `track_background_task`). `run_ingest(...)` acquires the per-space lock and runs
(test seam: optional `model=` param, default `build_model`). Steps:

1. **Fetch** — `source_fetcher.fetch_content(...)` dispatches on `ingestion_mode` →
   a plain string truncated at `GLOSSA_INGEST_MAX_SOURCE_CHARS`: **push** =
   `content_inline`; **pull** = `fetch_callback` HTTP; **url** =
   `url_fetcher.fetch_url_as_markdown`; **upload** = `storage.read_asset` →
   `doc_parser.parse_asset_to_text`. Failures wrap as `SourceFetchError`.
2. **Extract (single-shot)** — `extract.extract_from_source(...)` runs `extract_agent`
   (structured output `ExtractionOut{entities[], source_summary_markdown, log_blurb}`).
   The prompt asks for **durable candidates only** (≤ `GLOSSA_INGEST_MAX_CANDIDATE_ENTITIES`),
   not every mention. Each `EntityOut` carries `type/title/slug/page_path` plus
   `page_action` (`update_existing`\|`create_candidate`\|`summary_only`) and
   `importance` (1–5). Records `Operation.INGEST_EXTRACT`.
3. **Candidate prep (deterministic)** — `_maintainer_entities(...)` drops
   `summary_only` candidates, dedups, and **canonicalizes** each against existing
   `entities/*` pages (slug match on title or path → reuse the canonical path and
   force `update_existing`), sorts by importance, and caps at
   `GLOSSA_INGEST_MAX_CANDIDATE_ENTITIES`. This is what the maintainer receives.
4. **Maintainer agent** — `agents.run_maintainer(...)` runs `maintainer_agent` over an
   in-memory `WorkingCopy` (`working_copy.py`). Read tools: `read_index`, `list_pages`,
   `search_pages` (dedup), `read_outline`, `read_section`, `read_page`. Write tools
   mutate the working copy only: `replace_in_section` / `replace_section` /
   `add_section` / `remove_section` / `create_page` (entity **or** synthesis) /
   `set_frontmatter`. The model makes minimal **surgical** edits (no full rewrites),
   dedups into existing pages, and adds synthesis pages. An `@output_validator`
   (and the flush) enforce, via `ModelRetry`: required frontmatter keys; **no broken
   `[[wikilinks]]`** (every `/`-bearing target must resolve to a known page — the
   not-yet-written `summaries/src-<id>` is treated as known); and the **synthesis
   rule** — a `synthesis`/`comparison` page (or any `syntheses/…` path) must link
   **≥2 `entities/…` pages** and cite **≥1 `summaries/src-…`**. Edits use
   `glossa/utils/md_sections.py`; links are normalized with `glossa/utils/wikilinks.py`.
   Guardrails: `GLOSSA_INGEST_MAX_AGENT_STEPS` (request cap via `UsageLimits`),
   `…_MAX_PAGES_PER_RUN`, `…_MAX_EDIT_BYTES`, `…_AGENT_RETRIES`; hitting the step cap
   ends the run cleanly (partial flush + a log note). Records `Operation.INGEST_UPDATE_PAGE`.
5. **Flush (deterministic)** — `agents.flush_working_copy(...)` re-validates each
   touched page (same checks as step 4), auto-stamps `updated_at`, merges
   `source_refs` (incl. this source), enforces quota, and writes via
   `page_writer.upsert_page`. Created-vs-updated is derived from the flush, not the
   model's self-report.
6. **Summary page (deterministic, after flush)** — `build_summary_page` + `upsert_page`
   writes `summaries/src-<id>` **after** the maintainer flush, linking only the
   canonical `entities/…` pages **actually created/updated this run**
   (`_summary_entity_paths`) — so the summary never points at pages that don't exist.
7. **Index + Log (deterministic)** — `index_writer.regenerate_index(...)` rebuilds
   `index.md` (grouped by category, with a dedicated **Notes** section for `notes/…`);
   `log_writer.append_log_entry(...)` appends `## [iso] ingest | <title>` +
   created/updated bullets.
8. **Finalize + webhooks** — Job→`succeeded`, Source→`done`, Space stats bumped;
   `webhook_delivery.fire(..., WebhookEvent.JOB_COMPLETE, payload)`. On exception
   `_run_ingest_safely` marks the Job `failed` and fires `JOB_FAILED`.

Prompts live in `glossa/ingest/prompts.py` (`SYSTEM_INGEST_EXTRACT`,
`SYSTEM_INGEST_MAINTAIN`, …). Agents return validated structured output (no manual
JSON parsing). Quota/write safety stays in the deterministic flush — never delegated
to the model.

## Query flow — `glossa/query.py`

`answer_question(*, space_id, request, storage, settings, model=None) -> QueryResponse`,
two Pydantic AI agents:
1. **Route** (`query_route_agent`, `RouteOut`, temp 0.0) — given `index.md` + question →
   `{pages_to_load, reasoning}`, capped at `request.max_pages`; usage
   `Operation.QUERY_ROUTE`.
2. **Answer** (`query_answer_agent`, `output_type=str`, temp 0.2) — given the loaded
   pages → markdown answer with `[[path]]` citations; usage `Operation.QUERY_ANSWER`.
Then `_resolve_cited_sources` extracts wikilinks → page `source_refs` → `Source`
docs → `CitedSource{id, title, external_uri}`. Routing respects the caller's
`max_pages` (both the agent prompt and a hard slice of `pages_to_load`).

## Chat flow — `glossa/chat.py`

`answer_chat(...)` / `chat_event_stream(...)` run one `chat_agent` (Pydantic AI,
`output_type=str`, temp 0.2) with read tools — `read_index`, `read_recent_log`
(tail of `log.md`), `search_pages` (title/path scoring), `read_page` (each distinct
page counts against `request.max_pages`, enforced by `ModelRetry`). With
`request.allow_writes`, a `save_note` tool writes a compact `notes/<slug>` page
(`PageKind.CUSTOM`) — but only when the user explicitly asks to save; it validates
the note's wikilinks, inherits `source_refs` from cited pages, then (under the
per-space lock) `page_writer.upsert_page` → `index_writer.regenerate_index` →
`log_writer.append_log_entry(kind="chat", …)`. Usage is `Operation.CHAT`. Chat is
request-scoped (no Job, no background task) and never touches canonical
entity/topic/synthesis pages.

`chat_event_stream` uses `chat_agent.run_stream_events(...)` and yields SSE
(`_sse`): `delta` (text deltas), `tool_call` / `tool_result` (args/results passed
through `_preview`, truncated so page bodies aren't streamed), and a terminal
`final` carrying the full `ChatResponse`. `streaming_response(...)` wraps it in a
Starlette `StreamingResponse(media_type="text/event-stream")`.

## Lint flow — `glossa/lint/`

`enqueue_lint(*, space_id, app) -> Job` → `run_lint(...)` under the per-space lock:
1. **scanner** (deterministic) — `scanner.load_pages` then `scan_deterministic`:
   **broken_link** (`[[target]]` not in known paths, system pages excluded) and
   **orphan** (zero inbound wikilinks).
2. **contradictions** (`contradictions_agent`) — runs **only** on pages that cite
   **≥2 source summaries**. `source_ids_for_contradiction_check(page)` prefers the
   page's actual `[[summaries/src-…]]` citations and falls back to `source_refs`;
   pages below 2 are skipped (they can't contradict themselves).
   `contradictions.check_page_for_contradictions(*, model, provider, …)` loads those
   summaries (stripping frontmatter + the entity-list / linked-pages tail via
   `_summary_for_prompt`, so the model sees claim text, not link noise) →
   `ContradictionsOut` findings with `kind ∈ {contradiction, supersession}`; usage
   `Operation.LINT` per page actually checked.
3. **report** — `report_writer.write_report(...)` writes `lint_report.md`
   (sectioned, `kind: system` frontmatter); `append_lint_log_entry(...)` adds a
   `## [iso] lint | <summary>` log line. Job result carries `lint_findings` +
   `lint_summary` (counts per category); fires `JOB_COMPLETE` with `kind: lint`.

## Concurrency — `glossa/concurrency.py`

- `lock_for_space(space_id) -> asyncio.Lock` — lazily cached per space; ingest and
  lint both acquire it, so they never race within a space.
- `track_background_task(task)` — keeps a strong ref in a module set, auto-discards
  on done.
- **Caveats (MVP):** in-process only. Jobs in flight at process restart stay stuck
  in `running`; multi-worker deployments need a real worker (Arq/RQ/Celery) and a
  distributed lock (Redis). The rate limiter is likewise in-process.

## Recipes — extending Glossa

**Add an API endpoint.** Add the handler to the relevant router in `glossa/routes/`
(or a new router included in `main.py`). Reach state via
`request.app.state.{settings,storage}`. Define request/response Pydantic models
(reuse/extend those in `glossa/models/`). Enforce scope with the auth dependency
and keep tenant filtering (404, not 403, on cross-tenant). Add tests
(`reference/testing.md`) and update `reference/api.md`.

**Add a model field or enum value.** Edit the model in `glossa/models/`; if it
affects stored docs, update writers/readers and any backfill in `scripts/`. Update
`reference/data-model.md`. Keep enum *values* (the wire strings) stable.

**Add a webhook event.** Extend `WebhookEvent` in `glossa/models/webhook.py` and
fire it via `webhook_delivery.fire(...)` at the right point. Document it in
`reference/data-model.md` + `reference/api.md`.

**Add a storage backend / LLM provider.** For storage, implement the interface
above and wire the choice in `main.py`'s lifespan. For an LLM provider, extend the
`build_model` registry in `glossa/llm/models.py` (and add the matching
`pydantic-ai-slim` extra). Update `reference/internals.md` + `reference/config.md`.

**Add a Job kind.** Add to `JobKind`, write an `enqueue_*`/`run_*` pair following
the ingest/lint shape (per-space lock + `track_background_task` + Job status
transitions + webhook), and extend `JobResult` if it returns new data.

**Move off the in-process runner.** The `Job` model + `asyncio.Task` split is
designed so `enqueue_*` can hand off to Arq/RQ/Celery and `lock_for_space` can
become a Redis lock without changing the API contract — that's the intended
upgrade path.

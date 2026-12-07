---
name: glossa
description: >
  Work with and extend Glossa — the LLM-maintained-wiki service in this repo
  (FastAPI + MongoDB + MinIO, plus an MCP server, one-way Obsidian sync,
  multi-tenant API-key auth, per-tenant quotas, and a Jinja2/HTMX dashboard).
  Use whenever the task touches Glossa: calling its HTTP API or the Python
  GlossaClient, wiring the glossa-mcp server into Claude Desktop/Code/Cursor/Zed,
  mirroring a Space into an Obsidian vault, signing or verifying webhooks, or
  changing internals (routes, the 5 data models, storage backends, LLM drivers,
  the ingest/query/lint pipelines, auth/quota) and writing tests for them.
---

# Glossa

> **Glossa = LLM-maintained wikis as a service. Markdown is the contract.**
> You feed it raw sources (papers, articles, transcripts, web pages); it keeps a
> structured, interlinked markdown wiki current — entity pages, syntheses, an
> index, a log. You *query the wiki* instead of re-retrieving and re-synthesizing
> every time. The wiki is just markdown files in object storage; you can
> `aws s3 sync` it and open it in Obsidian.

This skill is the working knowledge for building **with** Glossa (API / SDK / MCP
/ Obsidian / webhooks) and for changing Glossa **itself** (routes, models,
pipelines, storage/LLM backends). Read this page first, then open the focused
reference under `reference/` for whatever you're doing.

## Mental model — three layers, five objects, three interfaces

Glossa is a **three-layer** system: **raw sources** are immutable evidence; the
**generated markdown wiki** is a working layer rebuilt from them; **`schema.md`**
is the operating contract that tells the LLM how to maintain that wiki (layers,
page types, linking/citation rules, ingest/query/chat/lint rules). New spaces get
a rich default `schema.md` from `glossa/storage/defaults.py`.

The control plane is five objects. Learn these and the rest follows.

| Object | One line |
|---|---|
| **Space** | One wiki. Owned by a tenant. Backed by one object-storage bucket prefix. `id` = `gls_…` |
| **Source** | One raw artifact. `push` (content inline) or `pull` (fetch_callback). `id` = `src_…` |
| **Page** | One markdown file, `kind`-typed via frontmatter (`entity`, `topic`, `summary`, `synthesis`, …). |
| **Job** | One async op (`ingest`, `lint`, `reindex`) with a `status` + `result`. `id` = `job_…` |
| **Webhook** | Host integration callback, Stripe-style signed. `id` = `wh_…` |

Three pluggable interfaces (see `reference/internals.md`):

- **`StorageBackend`** — where pages live (MinIO today; in-memory for tests; FS/S3 later).
- **Model layer (Pydantic AI)** — who runs inference. `build_model` turns a Space's
  `llm_config` (provider / model / base-url / api-key) into a Pydantic AI model
  (any provider — OpenAI-compatible, Anthropic, …). One driver, no legacy modes.
- **SourceProvider** *(implicit)* — `push` (content stored), `pull` (`fetch_callback` keeps the host system-of-record), `url` (fetch a link), `upload` (parse a file).

**The contract is stable; the implementation behind it is not.** Treat the API
surface, the 5-object model, the bucket layout, and the webhook signature format
as the public contract. Everything in `reference/internals.md` (pipeline steps,
function names, the in-process job runner) is implementation that can change.

## The flow at a glance

```
POST /spaces                                  → create a wiki (Space)
POST /spaces/{id}/sources                     → hand it a Source (push or pull)
POST /spaces/{id}/sources/{sid}/ingest        → queue an ingest Job
GET  /jobs/{job_id}                            → poll until succeeded   (or subscribe a webhook)
POST /spaces/{id}/query   { "question": … }   → synthesized answer + citations back to sources
POST /spaces/{id}/chat    { "messages": … }   → interactive wiki turn (read tools; optional saved note)
POST /spaces/{id}/lint                         → queue a lint Job (orphans / broken links / contradictions)
```

Ingest (per source): **fetch → extract entities (LLM) → merge each entity page
(LLM) → write summary → regenerate index → append log → fire webhooks.** Jobs are
serialised per-space (one ingest/lint at a time). Full detail in
`reference/internals.md`.

## Reference map — open what you need

| You're doing… | Read |
|---|---|
| Calling the HTTP API; need exact endpoints, request/response shapes, scopes, errors | `reference/api.md` |
| Need field names / enums / frontmatter / slug rules / bucket layout | `reference/data-model.md` |
| Setting env vars, auth modes, bootstrap, OAuth, quotas config | `reference/config.md` |
| Using the Python `GlossaClient`, verifying webhooks, wiring MCP, syncing Obsidian, building a host integration | `reference/integrations.md` |
| Changing routes/models/pipelines, adding a StorageBackend or LLM provider, understanding ingest/query/lint internals & concurrency | `reference/internals.md` |
| Writing or running tests (fixtures, fake LLM, endpoint test client) | `reference/testing.md` |

## Run it locally

```sh
docker compose up --build
# API:   http://localhost:8200/docs   (OpenAPI — the live, authoritative endpoint list)
# MinIO: http://localhost:9001        (glossa / glossa-secret)
# Mongo: localhost:27017
```

`docker compose up` starts in **`GLOSSA_AUTH_REQUIRED=false`** (self-host/dev): no
token needed, every request gets a synthetic admin context. Set
`GLOSSA_AUTH_REQUIRED=true` and issue real `glsk_live_…` keys to enforce tenants.

Tests / lint / format (run before committing — see `reference/testing.md`):

```sh
pip install -r requirements-dev.txt
pytest
ruff check .
ruff format --check .
```

## Quickstart — drive the API end to end

In hosted mode every call carries `Authorization: Bearer glsk_live_…`. Bootstrap
the first key with `GLOSSA_BOOTSTRAP_ADMIN_API_KEY` (a synthetic admin token — no
DB row), use it once to create a tenant + real key, then unset it.

```sh
BASE=http://localhost:8200
# In dev (auth_required=false) you can drop the Authorization header entirely.
AUTH="Authorization: Bearer $GLOSSA_BOOTSTRAP_ADMIN_API_KEY"

# 1. Tenant + key (admin)
TID=$(curl -s -X POST $BASE/admin/tenants -H "$AUTH" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Acme","owner_email":"ops@acme.com"}' | jq -r .id)
KEY=$(curl -s -X POST $BASE/tenants/$TID/api-keys -H "$AUTH" \
  -d '{"label":"prod"}' | jq -r .plaintext)          # plaintext shown ONCE

# 2. Space
SID=$(curl -s -X POST $BASE/spaces -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Research Wiki"}' | jq -r .id)

# 3. Source (push) → ingest → poll
SRC=$(curl -s -X POST $BASE/spaces/$SID/sources -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Q3 report","ingestion_mode":"push","content_inline":"Allianz reported …"}' | jq -r .id)
JOB=$(curl -s -X POST $BASE/spaces/$SID/sources/$SRC/ingest -H "Authorization: Bearer $KEY" | jq -r .id)
curl -s $BASE/jobs/$JOB -H "Authorization: Bearer $KEY"     # poll: queued→running→succeeded

# 4. Query
curl -s -X POST $BASE/spaces/$SID/query -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"question":"What did Allianz report?"}'
```

(Python equivalent via `GlossaClient` is in `reference/integrations.md`.)

## Conventions that bite if you miss them

- **Logical page path vs storage key.** A Page's `path` in the DB has **no
  `pages/` prefix and no `.md`** (e.g. `entities/companies/allianz`). The storage
  object key is `pages/{path}.md`. Wikilinks and `index.md` use the logical path:
  `[[entities/companies/allianz]]`. Summaries live at `summaries/src-<source_id>`.
- **Cross-tenant access returns 404, never 403.** Glossa never reveals whether
  someone else's space/job/page exists. Quota-exceeded returns **402**.
- **Keys are shown once.** `POST …/api-keys` returns `plaintext` exactly once;
  only the SHA-256 hash is stored. Lost = rotate.
- **LLM config is provider-agnostic** (all inference via Pydantic AI). `llm_config` is `provider`/`model`/`base_url`/`api_key_ref` — `provider` selects any provider (`openai`, `anthropic`, …) and falls back to `GLOSSA_DEFAULT_LLM_PROVIDER` when unset. The old `mode=byo`/`hosted` (`LLMMode`) semantics are **gone**; Anthropic is just `provider: anthropic` (runs with thinking + prompt caching).
- **Jobs are in-process** (`asyncio.create_task`). A job in flight at restart is
  stuck in `running`; the per-space lock is an `asyncio.Lock` (single-worker).
- **Chat is request-scoped and read-mostly.** `POST …/chat` reads the wiki
  (index / recent log / pages under a page budget) and only writes when
  `allow_writes=true` **and** the user explicitly asks to save — as a `notes/<slug>`
  page. Ingest, not chat, owns canonical entity/topic/synthesis pages.
- **The Obsidian sync is one-way.** Glossa owns the wiki; Obsidian is a local
  read/browse surface. Don't build write-back.
- **Raw-source immutability is partial.** `push`/`upload` sources are stable, but
  `url`/`pull` refetch external content at ingest time (no snapshot yet), so a
  re-ingest can see different text.

## Keeping this skill accurate

This skill is part of Glossa's contract surface — **when you change that surface,
update the skill in the same change.** Specifically:

- **New/changed/removed route or request/response field** → update `reference/api.md`.
- **New/changed model field or enum value** (Space/Source/Page/Job/Webhook/Tenant/
  ApiKey/User/TenantMember, or any `*Kind`/`*Status`/`Scope`/`*Event`) → update `reference/data-model.md`.
- **New/changed `GLOSSA_*` env var, auth mode, or quota dimension** → update `reference/config.md`.
- **Change to the Python client, MCP tools/resources, Obsidian CLI flags, or
  webhook signature format** → update `reference/integrations.md`.
- **Change to ingest/query/lint pipeline, the StorageBackend or model layer (Pydantic AI),
  or concurrency model** → update `reference/internals.md`.
- **Change to test fixtures / fake LLM / how the test client is built** → update `reference/testing.md`.

The live OpenAPI at `/docs` is the source of truth for endpoints; if this skill
ever disagrees with the code, the code wins — fix the skill. `README.md` is the
human-facing companion to this skill; keep the two consistent.

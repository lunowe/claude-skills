# Glossa configuration reference

All settings live in `glossa/config.py` (a pydantic `Settings`); env vars use the
`GLOSSA_` prefix. Access via `from glossa.config import get_settings; s = get_settings()`.
Copy `.env.example` → `.env` to start. Model strings in `.env.example` are
illustrative placeholders; the code defaults are below.

## Server / infra

| Env var | Default | Meaning |
|---|---|---|
| `GLOSSA_MONGO_URI` | `mongodb://localhost:27017` | MongoDB connection |
| `GLOSSA_MONGO_DB` | `glossa` | DB name |
| `GLOSSA_MINIO_ENDPOINT` | `localhost:9000` | S3-compatible endpoint |
| `GLOSSA_MINIO_ACCESS_KEY` | `glossa` | MinIO access key |
| `GLOSSA_MINIO_SECRET_KEY` | `glossa-secret` | MinIO secret key |
| `GLOSSA_MINIO_BUCKET` | `glossa-spaces` | Bucket holding all spaces |
| `GLOSSA_MINIO_SECURE` | `false` | TLS to MinIO |
| `GLOSSA_API_HOST` | `0.0.0.0` | Bind host |
| `GLOSSA_API_PORT` | `8200` | Bind port |

## LLM — inference (provider-agnostic, via Pydantic AI)

| Env var | Default | Meaning |
|---|---|---|
| `GLOSSA_DEFAULT_LLM_PROVIDER` | `openai` | Default Pydantic AI provider for spaces that don't set `llm_config.provider` |
| `GLOSSA_DEFAULT_LLM_ENDPOINT` | `None` | OpenAI-compatible base URL (fallback `base_url` for the `openai` provider) |
| `GLOSSA_DEFAULT_LLM_MODEL` | `gpt-4o-mini` | Fallback model name (any provider, when `llm_config.model` is unset) |
| `GLOSSA_DEFAULT_LLM_API_KEY` | `None` | Fallback API key |

> `GLOSSA_DEFAULT_LLM_MODE` is **gone** — `LLMMode` and the legacy `byo`/`hosted`
> modes were removed. Selection is purely provider-based now.

## LLM — Anthropic (`provider: anthropic`)

Provider-specific settings — no separate legacy "hosted mode". Runs with adaptive
thinking + effort + ephemeral system-prompt caching. The model name comes from
`llm_config.model` (or `GLOSSA_DEFAULT_LLM_MODEL`), not a dedicated env var.

| Env var | Default |
|---|---|
| `GLOSSA_ANTHROPIC_API_KEY` | `None` |
| `GLOSSA_ANTHROPIC_EFFORT` | `high` |
| `GLOSSA_ANTHROPIC_MAX_TOKENS` | `16000` |
| `GLOSSA_ANTHROPIC_ENABLE_THINKING` | `true` |

Per-space `llm_config.api_key_ref` may be `"env:OPENAI_API_KEY"` /
`"env:ANTHROPIC_API_KEY"`; provide those keys in the environment too. See
`reference/internals.md` § Model layer for resolution order. Providers beyond
`openai`/`anthropic` need the matching `pydantic-ai-slim` extra installed.

## Ingest

| Env var | Default | Meaning |
|---|---|---|
| `GLOSSA_INGEST_MAX_SOURCE_CHARS` | `200000` | Single source cap (no chunking yet — longer is truncated) |
| `GLOSSA_INGEST_MAX_CANDIDATE_ENTITIES` | `12` | Max durable entity candidates the extractor returns / the maintainer receives (deduped + canonicalized) |
| `GLOSSA_INGEST_MAX_UPLOAD_BYTES` | `25000000` | Max bytes for a single `upload`-mode file (413 if exceeded) |
| `GLOSSA_INGEST_MAX_AGENT_STEPS` | `40` | Max maintainer tool calls (model requests) per ingest; cap → clean partial flush |
| `GLOSSA_INGEST_MAX_PAGES_PER_RUN` | `12` | Max distinct pages one ingest may touch |
| `GLOSSA_INGEST_MAX_EDIT_BYTES` | `200000` | Max total bytes written across a maintainer run |
| `GLOSSA_INGEST_AGENT_RETRIES` | `2` | Pydantic AI retries for maintainer output/tool validation |
| `GLOSSA_LITEPARSE_OCR_ENABLED` | `false` | Enable LiteParse OCR (Tesseract) for scanned uploads |
| `GLOSSA_URL_FETCH_TIMEOUT_SECONDS` | `30` | HTTP timeout when fetching a `url`-mode link |
| `GLOSSA_URL_FETCH_USER_AGENT` | `GlossaBot/0.1 (+…)` | User-Agent sent when fetching `url`-mode links |

`url`-mode ingestion uses **`trafilatura`** (fetch + readable-content→markdown);
`upload`-mode uses **`liteparse`** (`run-llama/liteparse`, local, no API key) to
parse documents to text. Both are in `requirements.txt`; their imports are lazy,
so the rest of Glossa (and the test suite) runs without them installed. LiteParse
parses PDFs natively but needs **LibreOffice** (Office formats), **ImageMagick**
(images), and **Tesseract** (OCR) on the host — the `Dockerfile` installs all
three; drop that apt layer for a smaller PDF-only image.

## Auth modes

| Env var | Default | Meaning |
|---|---|---|
| `GLOSSA_AUTH_REQUIRED` | `false` | `false` = self-host/dev (no header → synthetic admin); `true` = hosted (no/bad header → 401) |
| `GLOSSA_BOOTSTRAP_ADMIN_API_KEY` | `None` | Token that grants a synthetic admin context with no DB row. Issue real keys with it, then unset. |

`docker compose up` runs `auth_required=false` so existing local tooling (MCP,
Obsidian sync) works tokenless. Flip to `true` + issue `glsk_live_…` keys for
tenant enforcement.

## MCP / client / Obsidian helpers

| Env var | Default | Used by |
|---|---|---|
| `GLOSSA_BASE_URL` | `http://localhost:8200` | client, MCP server, **OAuth redirect URIs** |
| `GLOSSA_DEFAULT_SPACE_ID` | `None` | MCP/client default when a call omits `space_id` |
| `GLOSSA_API_TOKEN` | `None` | Bearer token the client/MCP forwards |
| `GLOSSA_OBSIDIAN_VAULT` | `None` | Obsidian vault root |
| `GLOSSA_OBSIDIAN_SUBDIR` | `Glossa` | Subfolder inside the vault |
| `GLOSSA_OBSIDIAN_PAGE_LIMIT` | `1000` | Max pages to mirror |

## Dashboard / sessions / OAuth

| Env var | Default | Meaning |
|---|---|---|
| `GLOSSA_BASE_URL` | `http://localhost:8200` | Public base URL (required for OAuth redirect URIs) |
| `GLOSSA_SESSION_COOKIE_NAME` | `glossa_session` | Session cookie name |
| `GLOSSA_SESSION_TTL_HOURS` | `168` | Session lifetime (7 days) |
| `GLOSSA_SESSION_COOKIE_SECURE` | `false` | Set `true` behind HTTPS in prod |
| `GLOSSA_GOOGLE_OAUTH_CLIENT_ID` / `_SECRET` | `None` | Google OAuth app |
| `GLOSSA_GITHUB_OAUTH_CLIENT_ID` / `_SECRET` | `None` | GitHub OAuth app |
| `GLOSSA_OAUTH_STATE_TTL_MINUTES` | `10` | PKCE/CSRF state lifetime |

Register these provider callbacks with each IdP:
`${GLOSSA_BASE_URL}/auth/google/callback`,
`${GLOSSA_BASE_URL}/auth/github/callback`. On first sign-in Glossa creates a
`User`, a starter tenant (`"{name}'s Workspace"`), and an `owner` membership.

## Provider keys (for per-space `api_key_ref`)

| Env var | Meaning |
|---|---|
| `OPENAI_API_KEY` | Referenced by `api_key_ref: "env:OPENAI_API_KEY"` |
| `ANTHROPIC_API_KEY` | Referenced by `api_key_ref: "env:ANTHROPIC_API_KEY"` |

## Self-hosting notes

- Dashboard works without OAuth creds in `auth_required=false`, but the only way
  in is the bootstrap-admin API path (no human sign-in). Fine for local dev.
- For real deployments: set the four OAuth creds + `GLOSSA_AUTH_REQUIRED=true`,
  register a first user via OAuth, let them issue keys from the dashboard.
- Rate limiter and per-space lock are **in-process** — multi-worker deployments
  need Redis-backed coordination (deferred; see `reference/internals.md`).

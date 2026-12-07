---
name: loam
description: >
  Integrate any knowledge platform, host app, or agent with Loam — the
  knowledge substrate that ingests documents, chat episodes, and synthesized
  content from many sources and serves unified, policy-ranked retrieval
  (search, fused entity views, an emergent wiki) back over HTTP and MCP. Use
  when the task involves: pushing content into Loam (one-off, reconcile-loop,
  or webhook-driven), reading back via /v1/search, /v1/entities or /v1/wiki,
  minting or scoping loam_ API keys, subscribing to Loam webhooks and
  verifying their signatures, editing a tenant's wiki policy, or wiring the
  loam-mcp server into Claude Desktop/Code, Cursor, or Zed.
---

# Loam integration

Loam is one substrate for many knowledge sources. Hosts push content in over
HTTP; independent structurers (schema fields, an LLM-maintained wiki, a typed
relationship graph) impose order over shared canonical entities; projections
read it back re-ranked by an explicit policy (authority · validity · scope ·
salience · corroboration). Every search hit carries a `factors` breakdown
explaining its rank.

Three integration rules carry most of the design:

1. **Loam pulls nothing.** Hosts push over `POST /v1/ingest/*`. Identity is
   `(source_system, external_id)` — deterministic, so re-pushing is always
   safe: an unchanged content hash short-circuits (`status: "unchanged"`, no
   re-embedding, no LLM work). The idiomatic sync is therefore a *blind
   periodic re-push of everything* — cheap by contract, covers every write
   path in the source system, no per-path hooks.
2. **The host owns privacy and extraction.** Ship pre-extracted text; mask
   PII before it leaves your process; send opaque `author_ref`s, never
   display names.
3. **Authority is declared at ingest and only raised by humans.** Official
   docs > curated > LLM-synthesized > external > promoted chat > chat.
   Synthesized content (a wiki page, an LLM summary) enters at the SYNTHESIS
   tier — never as OFFICIAL.

## References

| File | Read when you need |
|---|---|
| [references/api.md](references/api.md) | The full HTTP surface: auth models, ingest/search/entity/wiki/wiki-policy/webhooks/keys endpoints with payloads, the scope + authority contract |
| [references/integration.md](references/integration.md) | Recipes: reconcile-loop sync, chat episodes + promotion, federating synthesized content, subscribing to webhooks (with a signature-verification snippet), cost controls |
| [references/mcp.md](references/mcp.md) | Wiring the read-only `loam-mcp` server into Claude Desktop/Code, Cursor, Zed — stdio and multi-tenant HTTP |

## Auth in one minute

Two mechanisms; pick by trust relationship:

- **Internal service peer** (host backend on the same bus): send
  `X-Internal-Secret: <shared>` + `X-Tenant-Id: <tenant>` on every request.
  Grants all scopes for that tenant.
- **API key** (third parties, desktop tools): `Authorization: Bearer loam_…`.
  Keys are **tenant-bound** (can never touch another tenant) and carry scopes
  from `ingest` / `read` / `admin`. Minting (`POST /v1/keys`) requires
  `admin` and is **non-amplifying** — a key can only mint keys with a strict
  subset of its own scopes. Give integrations the smallest scope that works:
  `read` for query-only tools, `ingest` for pushers, `admin` only for
  operators.

## Development

Repo: `/Users/lunowe/Coding/Loam` (if absent, ask where Loam is deployed —
the HTTP API is the contract, the repo is not required for integration).
`uv sync --extra dev --extra graph --extra mcp && uv run pytest` runs the
suite; `docker compose up -d` starts Mongo/Qdrant/Neo4j for dev;
`uv run uvicorn loam.api.app:app --factory` serves the API on :8000.

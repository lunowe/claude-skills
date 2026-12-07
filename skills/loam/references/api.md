# Loam HTTP API

Base URL: the Loam deployment root (dev: `http://localhost:8000`). All
endpoints are tenant-scoped; `/docs` (OpenAPI) on a running instance is
authoritative for wire shapes.

## Auth headers

| Caller | Headers |
|---|---|
| Internal service peer | `X-Internal-Secret: <shared>` + `X-Tenant-Id: <tenant>` (all scopes for that tenant) |
| Key holder | `Authorization: Bearer loam_…` (tenant-bound; scopes ⊆ {ingest, read, admin}) |

Scope errors are 403; a key can never read or write outside its tenant.

## The contract in four fields

- **`source_system` + `external_id`** → deterministic `document_id`. Same
  pair = same document; re-POSTs return `status: created | unchanged |
  revised`. `unchanged` (identical content hash) is free: no re-embed, no
  structuring. Choose stable external ids (`"{channel_id}:{thread_id}"`,
  `"transcript:{id}"`, `"{space}:{page_path}"`).
- **`scope`** — `{tenant_id, team_id?, domain?, acl[]}`. A hard retrieval
  filter first, a ranking signal second. `domain` is the light-weight
  "which area of the tenant" slot.
- **`authority`** — trust tier, int 0–100. `OFFICIAL=100`, `CURATED=80`,
  `SYNTHESIS=60`, `EXTERNAL=40`, `CHAT_PROMOTED=30`, `CHAT=10`. Declared at
  ingest; only a human promotion event raises it.
- **Provenance** is stamped by Loam code, never by an LLM; `occurred_at` is
  the event time (bi-temporal: a Tuesday chat about a change effective next
  quarter keeps both times).

## Ingest

```bash
POST /v1/ingest/documents        # scope: ingest
{
  "kind": "document",
  "source_system": "myplatform",
  "external_id": "stable-id-123",
  "title": "…",
  "text": "…pre-extracted text or markdown…",
  "language": "de",
  "authority": 80,
  "occurred_at": "2026-08-01T12:00:00Z",   # optional event time
  "scope": {"tenant_id": "vfl", "team_id": null, "domain": null, "acl": []},
  "metadata": {"anything": "opaque, returned on hits"}
}
→ {"document_id": "…", "status": "created|unchanged|revised", "job_id": "…"}
```

`POST /v1/ingest/episodes` is the same shape plus
`messages: [{message_id, author_ref, sent_at, text}]` (text is rendered from
messages if omitted). Chat enters at authority 10;
`POST /v1/promote/{document_id}` raises it to 30 (the human "this is right"
gesture) → `{"document_id", "authority": 30}`.

## Read

```bash
GET /v1/search?q=…&tenant_id=…&team_id=&domain=&top_k=10&min_authority=   # scope: read
# hits: [{document_id, title, kind, text, score, authority,
#         factors: {retrieval, authority, validity, scope, salience, corroboration}}]

GET /v1/entities/{entity_id}?tenant_id=…       # fused view: entity + aliases,
#   schema records, wiki_pages, graph relationships — "everything about X"
GET /v1/entities:by-name?name=…&tenant_id=…    # name → canonical entity_id
GET /v1/wiki?tenant_id=…&prefix=produkte/      # emergent wiki: list pages
GET /v1/wiki/{path}?tenant_id=…                # one page's markdown
```

## Wiki policy (per-tenant steering of the emergent wiki)

The LLM-maintained wiki follows an editable markdown policy (page types,
paths, dedup and section conventions) — per tenant, optionally per domain,
falling back `(tenant, domain)` → `(tenant)` → built-in default. Max 8000
chars.

```bash
GET /v1/wiki-policy?tenant_id=…&domain=…       # scope: read
→ {tenant_id, domain, markdown, is_default}
PUT /v1/wiki-policy                            # scope: admin
{"tenant_id": "…", "domain": null, "markdown": "# Wiki-Richtlinie…"}
```

## Webhooks (outbound, signed)

```bash
POST /v1/webhooks                              # scope: admin
{"url": "https://host.example/loam-hook", "events": ["document.ingested"]}
→ 201 {"webhook_id", "url", "events", "secret"}   # secret shown EXACTLY once
GET /v1/webhooks?tenant_id=…                   # scope: read (no secrets)
DELETE /v1/webhooks/{webhook_id}               # scope: admin; cross-tenant → 404
```

Events (`"*"` subscribes to all): `document.ingested` (created/revised only —
never fired for unchanged re-pushes), `document.structured` (structuring done;
carries `touched_entity_ids`), `document.promoted`. Delivery is best-effort,
no retries — reconcile from the read APIs if you miss one. Verification: see
integration.md.

## Keys

```bash
POST /v1/keys                                  # scope: admin, non-amplifying
{"name": "ci-pusher", "scopes": ["ingest"], "tenant_id": "vfl"}
→ 201 {…, "token": "loam_…"}                   # token shown EXACTLY once
```

## Cost brake

`LOAM_INGEST_DAILY_LIMIT` (server env, default off) caps created/revised
ingests per tenant per UTC day → 429 when spent. Unchanged re-pushes always
pass, so reconcile loops keep working against a spent budget.

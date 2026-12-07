# Integration recipes

How hosts wire their knowledge into Loam. Pick by what your system is.

## 1. System of record → reconcile loop (the default)

For a platform that owns structured/curated content (a document DB, a KB, a
CMS). Don't build per-write-path hooks — they always miss a path (imports,
admin tools, batch jobs). Instead:

1. **One-time backfill**: enumerate everything, `POST /v1/ingest/documents`
   each item with a stable `external_id` and the right authority tier.
2. **Periodic reconcile** (cron, e.g. every 6h): re-run the exact same push
   over the full corpus. Unchanged content short-circuits server-side
   (`status: "unchanged"`, no inference cost), so the steady state costs one
   HTTP round-trip per item; only the delta does real work.
3. Per-item failures: log and skip — never abort the run; the next tick
   heals. Deduplicate within a run on `external_id`.

Deletes are invisible to a push loop; if the source deletes content, track
tombstones on the host side (Loam delete API is future work — flag it, don't
fake it).

Reference implementation: ChatforenVFL `backend/app/arq_tasks/loam_sync.py`
(backfill + tick-scoped reconcile dispatch).

## 2. Chat → episodes + human promotion

Chat is a first-class source, not an afterthought. On the user gesture
("send to the knowledge pot" / span selection):

- **Mask first.** Run your privacy shield over every message *before* it
  leaves your process; map users to deterministic opaque `author_ref`s
  (e.g. salted SHA-256). Loam never sees display names.
- Push `POST /v1/ingest/episodes`, `external_id = "{channel}:{thread}"`,
  authority 10. Re-pushing the thread with new messages is safe (revision).
- Store the returned `document_id` on your thread record; the "this is
  verified" gesture calls `POST /v1/promote/{document_id}` (10 → 30).

Reference implementation: ChatforenVFL `backend/app/arq_tasks/loam_episodes.py`.

## 3. Synthesized content (LLM-maintained wikis, summaries, digests)

Federating a system whose output is itself LLM-derived (a wiki service, an
auto-summarizer, another RAG's syntheses):

- Ingest pages/summaries as documents at **SYNTHESIS (60)** authority —
  or CURATED (80) only where a human actually curates them.
- `external_id = "{container}:{path}"`; push on the source's
  page-updated events, plus a nightly full reconcile (recipe 1) for missed
  events and deletes.
- Carry the synthesis's own source references in `metadata` so search hits
  can deep-link past the synthesis to the original evidence.
- **Ask the Loam operator to exclude your `source_system` from the emergent
  structurer** (routing policy): re-wikiing a wiki page layers synthesis on
  synthesis and echoes. Entity extraction and the graph still run.

## 4. Reacting to Loam — webhooks

Register (admin scope) and verify every delivery:

```python
# pip-free: stdlib only
import hashlib, hmac, time

def verify(body: bytes, header: str, secret: str, tolerance: int = 300) -> None:
    parts = dict(p.strip().split("=", 1) for p in header.split(",") if "=" in p)
    ts = int(parts["t"])
    if abs(time.time() - ts) > tolerance:
        raise ValueError("stale webhook")
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts["v1"]):
        raise ValueError("bad signature")
```

Header: `X-Loam-Signature: t=<unix>,v1=<hex>`; event name in `X-Loam-Event`;
body is `{"event", "tenant_id", "delivered_at", "payload"}` (sorted keys).
Delivery is best-effort with no retries — treat webhooks as a freshness
optimization over your reconcile loop, never as the source of truth.

Typical uses: invalidate a host-side cache on `document.structured`; notify a
channel on `document.promoted`; mirror wiki updates on `document.ingested`.

## 5. Agent access

- **Your own backend agent**: call `GET /v1/search` and
  `GET /v1/entities/{id}` directly as native tools (internal-secret auth) —
  no MCP hop needed. Prefer the entity view for "tell me everything about X";
  search for open questions. Surface the `factors` breakdown when users ask
  "why this result".
- **Desktop/IDE agents and third parties**: the `loam-mcp` server
  (see mcp.md) with a read-only key.

## Operational notes

- Everything ships dark: gate your integration behind an env flag
  (`LOAM_SYNC_ENABLED`-style) so it can be enabled per environment.
- Budget: the server may enforce `LOAM_INGEST_DAILY_LIMIT` per tenant (429
  once spent; unchanged re-pushes still pass). Handle 429 by pausing the
  loop, not by retry-hammering.
- Language: content is language-tagged (`"de"` default at VFL); don't
  translate before ingest.

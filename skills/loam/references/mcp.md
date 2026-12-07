# loam-mcp — Loam over Model Context Protocol

A standalone process exposing Loam's **read** surface as MCP tools. It talks
to a running Loam HTTP API (never imports internals), so it runs anywhere a
`loam_…` key reaches the deployment. Full doc: `docs/MCP.md` in the Loam repo.

## Tools

| Tool | Purpose |
|---|---|
| `loam_search(query, team_id?, domain?, top_k=10, min_authority?)` | Policy-ranked hybrid retrieval; hits carry the `factors` breakdown |
| `loam_entity(entity_id)` | Fused view: aliases, schema records, wiki pages, graph relationships |
| `loam_entity_by_name(name)` | Name → canonical entity id (`{found: false}` on miss, not an error) |
| `loam_wiki(path?, prefix?)` | Read a wiki page's markdown, or list pages |

## Config (env)

`LOAM_MCP_BASE_URL` (default `http://localhost:8000`), `LOAM_MCP_API_KEY`
(a **read-scope** key — never ingest/admin; that's the right blast radius for
a credential pasted into a desktop config), `LOAM_MCP_TENANT` (must match the
key's tenant).

## Wiring

```bash
# Claude Code
claude mcp add loam \
  --env LOAM_MCP_BASE_URL=http://localhost:8000 \
  --env LOAM_MCP_API_KEY=loam_your_read_key \
  --env LOAM_MCP_TENANT=vfl \
  -- uvx --from /absolute/path/to/Loam loam-mcp
```

Claude Desktop / Cursor / Zed: same `command`/`args`/`env` shape in their MCP
config (`uvx --from /path/to/Loam loam-mcp`).

## Shared endpoint (HTTP, multi-tenant)

```bash
loam-mcp --http --host 0.0.0.0 --port 8080     # endpoint: /mcp
```

Each request's own `Authorization: Bearer loam_…` (+ optional `X-Loam-Tenant`)
is forwarded to Loam, so one endpoint serves many tenant-bound keys; requests
without a bearer fall back to the env key. Front with TLS — the bearer is the
authorization boundary.

## Minting the key

```bash
curl -X POST http://loam:8000/v1/keys \
  -H 'Authorization: Bearer loam_admin_key' -H 'Content-Type: application/json' \
  -d '{"name": "claude-desktop-<user>", "scopes": ["read"], "tenant_id": "vfl"}'
# → token returned exactly once
```

Note for host apps (e.g. Chatforen): your own backend chat agent should use
native HTTP tools against Loam, not MCP — no OAuth, no connector cap.

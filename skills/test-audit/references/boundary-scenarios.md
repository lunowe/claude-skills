# Behavioral proof scenarios

Read when changing outbound/provider requests, paid work (LLM or other metered
APIs), recovery paths, or defaults, or when making cache, billing, or
performance claims. Apply the [test value gate](../SKILL.md#authoring-gate) and
[proof policy](../../test-proof/SKILL.md#proof-policy).

## Scenario contracts

Use focused integration tests through production owners with fixed external
I/O fixtures. Keep independent unit contracts.

- **General:** name the caller-visible contract, credible regression, and proof
  limits. Use independent expected values and the caller's interface. Exact
  bytes, storage, call counts, and ordering belong in assertions when they
  protect storage, billing, delivery, or protocol contracts.
- **Vertical slices:** failing behavior, coherent repair, passing proof. A
  regression must fail on the original defect, not fixture setup; report
  unavailable baseline proof. Refactor under green tests; check distinct
  contracts before replacing redundant tests.
- **Outbound requests:** capture the final serialized request and resolved
  routing after real assembly: instructions/system prompt, tools and their
  order, input prefix, parameters, cache identity, endpoint, and auth mode.
  Prefix/cache reuse should share one preparation owner; document permitted
  differences.
- **Paid work:** keep a paid result or never request it. Preflight predictable
  failures before calling. Distinguish not sent, uncertain, completed, and
  persisted; reconcile uncertainty. Exactly-once claims need proof that retries
  cannot duplicate effects. Inject relevant failures and assert physical
  requests/usage, including rejected results. Local processing errors must not
  silently buy another call; preserve valid results without bypassing
  redaction, cancellation, or authorization.
- **Recovery:** prove recovery through its diagnostic consumer with a sanitized
  reason/outcome. Warn on unexpected degradation; expected recovery may use a
  documented structured outcome. Persist replay decisions, reconstruct, and
  exercise the next request. Cover relevant compaction, switching, and
  concurrent edits; transient errors must not become permanent bans.
- **Defaults:** exercise defaults across affected routes, auth modes,
  capabilities, and stored states through the owner that decides eligibility at
  execution time. Cover supported and unsupported cases, not copied capability
  tables or precomputed flags.
- **Cost/performance claims:** support them with comparable request counts,
  input/cached/output tokens (or equivalent units), and latency; name model,
  route, and conditions. Live cache or billing claims need live evidence; label
  estimates. Unrelated edits do not require paid benchmarks.

Use synthetic content; keep credentials out of captures. Select failure cases
from the changed contract. Needing many private controls suggests fragmented
ownership, not a need for more test-only exports.

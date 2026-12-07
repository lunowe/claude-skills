# Audit workflow

- Use after the [authoring gate](../SKILL.md#authoring-gate).
- Whole-subsystem campaigns: also follow [CAMPAIGN.md](../CAMPAIGN.md).

## Junk patterns

Reject new matches unless the [retention bar](#retention-bar) identifies an
independent contract. Audit existing matches:

- Assertion-free probes, self-comparisons, identity copiers, subject-generated
  expected values.
- Copied inventories/manifests/export lists; exact source/import/string greps.
- Private predicate/call-shape tests duplicating boundary proof; repeated
  invocations or per-caller replays of a shared helper.
- Test-only exports/globals/wrappers; production paths called only by tests.
- Mocks implementing the asserted behavior, or pretending distinct APIs match.
- Fixtures supplying receipts, admission, or callback ordering the owner should
  produce; persistence asserted against a store path the code never writes.
- Capability flags asserted instead of the promised delivery/acknowledgement.
- Negative controls passing on an unrelated guard or an unreachable rejection.
- Names promising behavior the inputs/assertions never exercise.

## Retention bar

- Keep independent public API, SDK, protocol, config, migration, storage,
  security, platform, default-value, prompt/wire-byte, generated cross-language,
  package, release, and architecture contracts. Keep observable ordering and
  credible regressions.
- Source inspection is valid when it is the cheapest independent guard of a
  user-facing key, byte, or path, and survives identifier-only refactoring.
- Static/slow is not a deletion reason. A baseline failure may be a product bug:
  reproduce and repair the owner; never delete the test for it.

## Candidate evidence

- Before editing: read the full test, production owner, entry point, callers,
  callees, siblings, overlapping proof, CI routing, and git history. For
  dependency-backed claims, inspect the dependency's source/types. Read root and
  scoped project instructions.
- Record for each candidate:
  - Exact name/location and the failure it can detect.
  - Non-test callers of the covered production/support seam.
  - Stronger remaining owner proof, or why none is needed.
  - History/reason it exists and the deletion it unlocks.
  - Risk and the focused validation command.
- Missing evidence: no deletion. Discovery is read-only; report before edits.
  Prefer a few high-confidence candidates. Parallel discovery may split by
  independent owner.
- Delete obsolete seams/dead paths; move retained regressions to their owner;
  consolidate generic package/dependency contracts.
- Prefer net-negative production LOC. Never add replacement implementation tests
  or turn uncertainty into cleanup.

## Validation and handoff

- Follow the [proof policy](../../test-proof/SKILL.md#proof-policy). Never edit
  the checkout during an active test run. Run owner and sibling tests.
- Removed source greps/plan assertions: exercise the owning executable or its
  dry-run mode instead.
- Run targeted lint/format and `git diff --check`. If the project has a
  changed-files check or lane selector, use it (dry-run first if available).
- Inspect `git diff --numstat`; get a final independent review.
- Report causes, removed categories/seams, retained false positives, proof/cost,
  production vs test/support LOC, PR state, and follow-ups.
- Commit/push/merge only when authorized through the project's normal workflow.
  Refresh from the main branch and rediscover before another audit batch.

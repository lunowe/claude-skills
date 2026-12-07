---
name: test-audit
description: "Use when writing, changing, reviewing, or pruning tests: gate every new test on real value, reject duplicate or implementation-coupled proof, and remove test-only production seams. Also covers whole-subsystem test-pruning campaigns."
---

# Test Audit

- Authoring gate applies to every new or changed test.
- Audits remove low-value proof in coherent owner batches; never chase deletion counts.
- Whole-subsystem campaign: read [CAMPAIGN.md](CAMPAIGN.md) first.
- Project instructions (`CLAUDE.md`, `AGENTS.md`, contributing docs) override
  this skill where they conflict, including rules on when tests are wanted at all.

## Authoring gate

Before adding a test, answer:

1. Which observable behavior, invariant, or independent contract does it protect?
2. Which credible regression makes it fail?
3. Why does existing proof miss it? Each contract gets one primary owner at the
   strongest boundary. Another layer needs a distinct transport/lifecycle risk.
   Extend tables/shared fixtures; consolidate repeated setup.
4. Does it need an export, flag, wrapper, or injection hook with no production
   caller? Move the proof to the real boundary instead.

- Use the [boundary and cost guide](references/writing-tests.md).
- Regression proof is earned only by a `sol-loop` **blocker/should** or a
  `break-it` **critical/major** finding, never by nits, declined findings, or
  edge-case review notes. Place it at the owning boundary, preferring
  E2E or integration over unit; unit tests are for pure logic (calculations,
  parsers, data transforms, permission rules).
- Regressions must fail pre-fix for the intended reason and pass after repair;
  report when baseline proof is unavailable.
- One regression at the owner covers a bug; never replay it at every crossed layer.
- Behavior-preserving refactors should not break the test.

## Junk patterns

- Reject self-comparisons, copied inventories, source greps,
  implementation/call-shape assertions, duplicate contracts, test-only seams,
  subject-generated expected values, mocks supplying the asserted behavior.
- Fixtures must not fabricate receipts/ordering the owner should produce, or
  claim a persistence path the code never writes.
- Negative controls must fail at the intended guard; names must match the
  exercised behavior.
- When auditing candidates, use the [full checklist](references/audit.md#junk-patterns).

## Retention bar

- Keep independent public API, SDK, protocol, config, migration, storage,
  security, platform, default-value, prompt/wire-byte, generated-code, package,
  release, architecture, and observable-ordering contracts. Static or slow does
  not mean disposable.
- Source inspection is acceptable only if it survives identifier-only refactors
  and guards an independent user-facing contract.
- Baseline failures may be real bugs to repair, not tests to delete.

## Audit and validation

- Before any audit edit: read [candidate evidence and workflow](references/audit.md#candidate-evidence);
  inspect full owners, callers, and history; record the remaining proof before deleting.
- Delete obsolete production seams together with their tests; never optimize for
  deletion counts.
- Follow the [proof policy](../test-proof/SKILL.md#proof-policy); don't edit
  files while a test run is active; run owner/sibling tests plus changed-file
  checks; then get an independent review.
- Report causes, retained contracts, proof/cost, production vs test LOC, and
  follow-ups. Commit/push/merge only with task authority.

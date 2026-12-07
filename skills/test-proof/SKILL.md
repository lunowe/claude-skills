---
name: test-proof
description: "Use when deciding which tests/checks prove a change (local vs CI, focused vs broad), when diagnosing failing tests, CI failures, or flakes, and when choosing proof for packages, containers, or live services. Pairs with test-audit for writing/reviewing tests."
---

# Test Proof

Choose proportional proof for a change, diagnose failures, and route
environment-sensitive proof to where it can actually run. Project instructions
(`CLAUDE.md`, `AGENTS.md`, contributing docs) override this skill where they
conflict.

## Proof policy

- **CI = default broad proof.** Once the change builds and focused tests pass,
  open the PR. CI runs the broad suites; don't delay a PR for full local runs.
- **Before the PR, prove locally and narrowly:** touched test files (single
  worker where supported), targeted typecheck, lint, format. Discover the
  commands from `package.json` scripts, `Makefile`, `pyproject.toml`,
  `justfile`, CI workflow files, or project docs; use the project's wrapper
  scripts over invoking the raw runner when they exist.
- **Remote/special environments are the exception.** Use them only for gaps
  neither CI nor the local machine can cover: another OS/device, live
  providers, long E2E, heavy benchmarks. If the local machine cannot safely
  cover a contract, record the gap; never fake proof.
- **Never rerun or re-push just to get green.** Fix real failures; read the CI
  failure classification/logs before attributing red to flakiness.
- Prove the changed contract, complete required gates, finish. Broaden or
  repeat only for changed inputs, failures, or a named unresolved risk.
- When authoring/reviewing tests, use the
  [boundary guide](../test-audit/references/writing-tests.md#prove-behavior-at-the-owning-boundary)
  and [test-audit](../test-audit/SKILL.md).

## Select the proof

- **Runtime defect:** reproduce through the real entry point (run the app, hit
  the endpoint, invoke the CLI); rerun it plus relevant siblings after the fix.
- **Ordinary source change:** the project's changed-files/affected check if it
  has one (e.g. `nx affected`, `turbo --filter`, a `check:changed` script),
  plus focused tests.
- **Public API/SDK/plugin contract:** test representative consumers, not a
  sweep of every consumer.
- **Build output, lazy imports, package boundaries:** include a real build.
- **CI workflow changes:** `git diff --check` plus a workflow linter if
  available (e.g. `actionlint`).
- **Docs only:** docs/link/format checks plus `git diff --check`; no runtime tests.
- Mocked-boundary proof is valid; state the live gaps it leaves.
- Release proof: pin and record candidate/tooling SHAs; proof never grants
  publication authority.

## Packages and containers

- Test the installable artifact (packed tarball, wheel, built image), not the
  source tree, when install/update behavior or package contents are the
  contract. Inspect the artifact's manifest, runtime files, and declared
  dependencies; manually installing a missing dependency is not final proof.
- Pin exact versions/digests for reruns and comparisons. If a requested
  version/tag is missing or broken, report it; don't silently substitute
  `latest`.
- Container proof uses isolated volumes/config paths and a free port; never
  reuse mounts or ports that belong to the operator's real instance.
- Rerun from evidence: read the failed lane's logs/artifacts and rerun the
  smallest command covering the failure, not the whole matrix.

## Source and state boundaries

- Never execute untrusted contributor/fork code, scripts, or config locally or
  with credentials. Use secretless CI for it; credentialed execution needs
  maintainer approval after review.
- Use isolated state and a free port. Never restart, edit, or test against the
  operator's running services or real data without explicit per-task approval.
  Preserve unrelated processes and shared dependency installs.
- Concurrent test/check commands: give each its own cache/temp paths or run
  serially; check scripts may run the test runner too. Never edit the checkout
  during an active test run.

## CI failures

- Bind the diagnosis to the exact SHA and job. Fetch failed logs once
  (`gh run view --log-failed`); prefer exact run/job state over stale PR rollups.
- Distinguish product, harness, infrastructure, credentials, and
  superseded-run cancellation. Snapshot passes locally but fails in CI:
  reproduce the CI platform's bytes (OS, runtime version, locale, line
  endings) before regenerating.

### Test failure policy

- Failures are defects. Make a bounded reproduction attempt (same shard/file
  order first); identify the owner; fix product, fixture, shared-state, or
  ordering bugs.
- Proven repair: add a regression when the failure meets the
  [regression bar](../test-audit/SKILL.md#authoring-gate) (blocker/should or
  critical/major); cite another owner's fix when applicable.
- If a safe fix cannot be established or completed: record the original
  failure, attempts, evidence, and uncertainty in the PR; continue under normal
  CI/review gates. A passing replay is not a proven fix.
- Never hide failures with retries, longer timeouts, weaker assertions, broader
  mocks, or altered baselines.

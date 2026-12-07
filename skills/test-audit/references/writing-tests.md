# Writing and adding tests

Boundary, cost, fixture, and regression guidance for new or changed tests.
Apply the [test value gate](../SKILL.md#authoring-gate) and the
[proof policy](../../test-proof/SKILL.md#proof-policy).

## Prove behavior at the owning boundary

Prove a caller-visible contract through its production owner with fixed external
I/O fixtures and independent expected values. Prefer focused integration tests
and independent unit contracts over mocked internal decisions or whole-product
boots. Name the credible regression and what the test cannot prove.

Work in vertical slices: failing behavior, coherent repair, passing proof.
Regressions must fail on the original defect, not fixture setup; report
unavailable baseline proof. Refactor under green tests and preserve distinct
contracts when consolidating coverage. Use synthetic content and keep
credentials out of captures.

For outbound requests, paid API calls, recovery paths, defaults, or
performance claims, read the [scenario contracts](boundary-scenarios.md) before
changing code or proof. Needing many private controls suggests fragmented
ownership, not a need for test-only exports.

## Cost budget

Measure each new or materially changed test file alone with the project's
runner (single worker where supported); report wall time.

- Target under ~5 seconds per file. Above ~30 seconds, explain the contract and
  why no cheaper layer proves it.
- Split oversized files by owner. If the project separates PR and
  release/nightly lanes, weigh moving slow proof there against PR risk; keep
  coverage without duplicating tests across lanes. Keep product E2E/live suites
  separate from unit/integration lanes.
- Inject clocks; avoid real timers, sleeps, and polling. Allocate free ports
  (port 0 or a shared allocator), isolate each file's state, and reuse
  suite-level server/process fixtures. Import narrow modules, not broad
  barrels. Fix shared state instead of adding serial configs or worker pins.
- Load heavy or compiled dependencies at collection time, not inside a test or
  hook whose timeout would absorb the warm-up. Prefer cooperative cancellation
  or fake timers over ad-hoc `Promise.race` timeout wrappers.

## Fixture hygiene

- **Temp directories:** create them through a shared helper tied to the test
  lifecycle (auto-cleanup in teardown, e.g. pytest `tmp_path`, a Vitest
  `afterEach` tracker). Avoid bare `mkdtemp` unless the test verifies raw
  temp-dir behavior; say why in a comment when you do.
- **Executable fixtures:** when copying files the test will later execute
  (stubs on `PATH`, shebang scripts, binaries), make sure no file descriptor is
  left open for writing, or parallel workers can hit `ETXTBSY`.
- **Module mocks:** when overriding a few functions, spread the real module so
  exports stay complete (e.g. Vitest `importOriginal`, Jest
  `jest.requireActual`). Pass-through gives export completeness only, not
  shared singleton state. Keep a closed mock only when isolating real state is
  the fixture's purpose, and say so in a comment above the mock.
- **Databases:** close and fully flush connection pools/WAL before opening the
  database with a raw connection or copying/hashing its files; otherwise expect
  busy errors or snapshots changing underneath the test.
- **Watchers, servers, background workers:** close them in teardown or disable
  watching when the test doesn't exercise it. Leaked timers land on a later
  test's fake clock and fail an unrelated file.

## Flake triage

Follow the [test failure policy](../../test-proof/SKILL.md#test-failure-policy).
Reproduce in the original shard/file order before running alone; order-only
failures usually mean an earlier file leaked shared state. Classify fixture
state, missing completion signals, and product races. Repair the producer. If a
removal caused the red, read that change's accepted tradeoffs before restoring
it. Choose repeat counts for the reproduced failure mode, not a fixed
clean-run quota.

## Adding regressions

For capacity/planning bugs, pass bounded synthetic inventories and fixed timing
through the real planner. Preserve coverage, ownership, and execution-budget
assertions; keep real-checkout inventory coverage in existing integration tests.

For bugs seen against live external services, prefer a CI-safe regression at
the smallest production composition that reaches the defect: real adapters with
captured requests, integration through the real request/session pipeline, or an
independent parser unit contract. Keep inherently live-only checks narrow and
opt-in (env-gated).

When a test derives its cases from a registry or catalog, make it fail on
unclassified new entries so new families cannot be skipped silently.

## Agent and LLM behavior evals

For skill/tool selection, instruction compliance, and multi-turn workflows,
start with fixed inputs and mock model providers: assert tool calls and order,
required file reads, and session wiring. Cover use-vs-avoid, gating, and prompt
injection. Add live evals only as opt-in, env-gated suites after the CI-safe
suite exists.

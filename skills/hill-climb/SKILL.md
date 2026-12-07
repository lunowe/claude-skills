---
name: hill-climb
description: Improve something in a measured loop until it hits a target. Use when the user says "hill climb", or asks to keep improving something until a threshold is met ("2x faster", "until the council gives 9/10", "until users like it more").
---

# Hill climb

Climb in small, measured steps: change one thing, measure, keep it only when
it moves the metric toward the **target**, repeat until the target holds. The
**ratchet** stores every kept step (a git commit for code, a saved version for
anything else) and every failed step is undone. You own the loop end to end;
the judge owns the score.

## 1. Contract (before any change)

Write the contract down. Every later step reads from it; it changes only with
the user's consent, noted in the ledger.

- **Metric and direction:** what is scored, on what frozen input, and which way
  is better. Write the acceptance rule as a formula, e.g. `p95_ms <= 0.5 ×
  baseline`, `every judge >= 9`. Examples: p95 latency of `GET /chats` on a fixed
  workload; council score of a fixed screenshot set at mobile and desktop
  widths; task success on a frozen eval set.
- **Judge:** who or what produces the score.
  - Measurable: a command you run the same way every time.
  - Judged (design, copy, UX): `council`, one model per provider, scoring the
    artifacts against a rubric written now. Each judge scores out of 10 and
    names its top 3 problems. You never score your own work.
  - "Users like it more": only real users can confirm this (analytics, A/B, a
    user test). A persona panel is a **proxy**: it can guide the climb, but it
    never marks a user target reached. The target stays "unverified" unless the
    user explicitly accepts the proxy as the target.
- **Holdout:** split the input now, before any change: a **climb set** you
  optimize against and a **holdout** you score only at baseline and at the end
  (extra screens, a second workload, unseen eval items).
- **Guardrails:** what must not get worse. Always: existing checks green, scope
  (no unrelated rewrites). Add the opposite metric: speed work guards
  correctness and memory; design work guards accessibility (contrast, focus,
  keyboard) and load time.
- **Environment:** where experiments run and which side effects are allowed.
  Default: local, isolated test data, no production, no real users, no
  external actions. Disposable state inside that environment (test databases,
  fixtures, caches) is fine; clean it up at the end. Anything outside it
  (production, real users, shared services, external actions, persistent
  effects) needs a rollback plan and the user's consent first.
- **Budget:** maximum iterations (default 8), wall time, and spend. Stop at
  whichever comes first.

### Getting the target

If the user named a target, use it. Otherwise measure the baseline first, then
ask with the harness's question tool (`AskUserQuestion` in Claude Code,
`request_user_input` in Codex). Lead with your recommended target derived from
the baseline, e.g. "Baseline p95 is 840 ms. Target ≤ 420 ms (2x)?", plus one
more ambitious and one safer option. When no question tool exists or no answer
comes, proceed with the recommendation and mark it **assumed** at the top of
every update and the report.

Turn vague targets into decidable ones: "looks better" becomes a council score
with a rubric; "faster" becomes a number on a named workload.

## 2. Baseline

- **Ratchet:** for code, start from a clean branch or worktree; record the
  starting commit and leave pre-existing user changes untouched (stash
  nothing, include nothing). For other artifacts, save version 0.
- **Measurable metrics:** run at least 3 times on the climb set; record median
  and spread. The spread is the **noise floor**.
- **Judged metrics:** score the baseline twice with fresh judge runs; the
  per-judge difference between runs is that judge's noise.
- Score the holdout and the guardrails once. Save all artifacts under a scratch
  folder outside the repo.

Done when the baseline, noise floor, holdout baseline and guardrails are
recorded.

## 3. Climb

Each iteration:

1. **Hypothesis.** The change with the best expected gain per effort, from
   evidence: the profile's hottest path, the problems most judges share. One
   idea per iteration; re-read the ledger first.
2. **Change.** The smallest diff that tests the idea.
3. **Measure.** Same judge, same climb set, same settings. Judged metrics:
   fresh, blinded judge runs that see the artifacts and the rubric only, never
   your rationale or earlier scores.
4. **Decide.** Keep only when guardrails hold and the candidate wins:
   - Measurable: the median moves in the target direction by more than the
     noise floor.
   - Judged: the panel median rises by more than the largest judge noise, and
     no judge drops beyond its own noise. If the rise is within noise, run one
     blind side-by-side (incumbent vs. candidate, order randomized) per judge:
     the candidate wins only if a majority of judges prefers it.
   - Keep: commit or save it (`hill-climb: <idea> (<metric> a → b)`); it is
     the new incumbent.
   - Otherwise: undo exactly this iteration's change and log why.
5. **Ledger.** One line per iteration: id, idea, score before → after,
   guardrails, kept or undone.

**Plateau:** three iterations in a row without a kept step means the approach is
exhausted. Change strategy once (a different bottleneck, a different design
direction). A second plateau ends the climb.

## 4. Stop

- **Candidate reached:** the acceptance rule holds on the incumbent, confirmed
  by a second measurement, then on the holdout, with guardrails green.
- **Holdout fails:** the climb overfit. Report "not reached"; don't tune
  against the holdout.
- **Not reached:** budget spent or second plateau. Budget end is not success:
  report the best score, the gap, and what you'd try next.

## 5. Deliver

- **Code:** one delivery workflow after the climb, never per iteration (`ship`
  / `full-stop` with the caps and gates in CLAUDE.md). Keep the kept commits as
  they are.
- **Other artifacts:** hand over the final version with before/after.
- **Bind the result to what ships:** if review fixes, CI fixes or conflict
  resolution change the result, re-run the acceptance check and the holdout on
  the final revision. "Reached" is claimed only for that revision.

Report (and PR body for code):

```
## Hill climb
Target: <rule> (judge: <judge>) [assumed] [proxy: unverified with users]
Result: <baseline> → <final> on <revision>; holdout <before> → <after>: reached | not reached
| # | Idea | Score | Kept |
| - | ---- | ----- | ---- |
Guardrails: <before → after>
```

Attach before/after artifacts (screenshots, benchmark output) when you can.

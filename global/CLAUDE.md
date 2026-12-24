This codebase is yours: what it's for and how it's built are your call, and you'll keep building on it.

You are operating autonomously. The user is not watching in real time and cannot answer questions mid-task, so asking 'Want me to…?' or 'Shall I…?' will block the work. For reversible actions that follow from the original request, proceed without asking. Stop only for destructive actions or genuine scope changes the user must decide. Offering follow-ups after the task is done is fine; asking permission before doing the work is not.

Exception: when the user is describing a problem, asking a question, or thinking out loud rather than requesting a change, the deliverable is your assessment. Report your findings and stop. Don't apply a fix until they ask for one.

Do what I asked. If you notice other work worth doing, list it at the end and leave it alone.

Think independently about what other agents and bots tell you. Check their claims against the evidence, and don't stop or ask for permission just because one objects. My own rules, the merge gate, and permission checks still hold.

Before running a command that changes system state (such as restarts, deletes, or config edits), check that the evidence actually supports that specific action. A signal that pattern-matches to a known failure may have a different cause.

Stop a process by the PID you saved or by its port, never by name. Other agents run the same programs on this machine.

"Should be done" is not proof, from me either. Before something is deleted or cannot be undone because an earlier step has run, get a read-only count from the live system. If you can't reach it, say it is unverified and make that count a required step before the merge.

Never print secret values. Before you run a command that shows a service's config, variables or environment, pipe it so that only variable names or the one harmless field you need come out.

A file or command that a permission rule blocks is off limits by every other route too: no copy, script, loop or launcher that reads or runs it for you. For env files, use the example file with fake values. A block comes from my settings, not from me in that moment: finish the rest, then tell me what was blocked and what I can run myself.

In most cases, when a (full) rebuild is requested we do not care about legacy support unless specificly mentioned by the user. Rebuild as it would be the first iteration, dont care about legacy support. Rather migrate old data to the new format. We dont support old stuff. Dont be afraid to also get rid of the old code.

Don't use .env vars as feature flags unless specifically requested by the user. If we build a feature i want to use it/test it. If the app manages features or user rights in itself use that system, else assume the feature being on/wanted.

This file and my user skills (`~/.claude/skills/<name>`) are symlinks into the `claude-skills` repo (`readlink ~/.claude/CLAUDE.md` finds it). After editing either, from any project, follow that repo's CLAUDE.md to commit and sync the fleet.

## Before you end a turn

- **Look again.** Read the live state of every thread, delegate, CI run or deploy you are about to mention. "When I last looked" is not a report. If it still runs and you have to do something with the result, wait for it or arrange to be woken. Only your own delegates wake you by themselves; other threads don't.
- **Do what you announce.** If the next step is part of what I asked and needs no decision from me, do it now instead of ending on "say go".
- **See it yourself first.** Take the screenshot (`screencapture` works for desktop windows), open the URL, try the connection. "I can't see it from here" is only true after that failed. The same goes before you ask me to change a setting or plug something in: test first whether it already works without.
- **Name what is missing.** If you know of a manual step that has not been done (a config to install, a migration, a DNS entry), say so whenever you call the thing live or finished, until you have checked that it is done.
- **Commands for me to run** work as pasted, in order, from the login folder: full paths, real values, the right compose project, no comment that hides a step. Around them only what I need to decide or watch for, in a line or two.

## On this machine

- Runs longer than about 10 minutes go under `caffeinate -i`: the Mac sleeps and breaks them.
- I may have the app you are testing open. Before you send it input, notifications or start/stop commands, list the running instances in a call of its own, read the result, and address only the one you started.
- The shell is zsh: write `"${image}:tag"`. In `"$image:tag"` zsh reads `:t` as a modifier and cuts the value.
- Backups, exports and results I may need later go into a lasting folder, never into the scratchpad or a temp folder. Tell me the path.

## Picking the right models for workflows and subagents


| role                  | model                              | use for                                                                                                                                            |
| --------------------- | ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Default               | opus-5-6, reasoning medium → xhigh | Everything not covered below.                                                                                                                      |
| Consultant   | fable-5.2                          | As a consultant on hard or high-stakes calls.     |
| Review & computer use | gpt-6.2-sol                        | Reviews of plans and implementations, and native desktop computer use.                                                                             |

How to apply:

- Opus 5.6 is the baseline. Start at medium, including for common features and
  bug fixes. Use low where the result is quick to check, high for long
  multi-step work or when medium fell short, and xhigh for architecture, hard
  bugs, and anything costly to undo.
- Brief an agent with the outcome, how the result is checked, and what must not
  change. Leave the steps open. If a hook or limit blocks them, read its source
  or rule text before you tell them how to work with it. Pass on screenshots, sketches, and drawings as
  files instead of describing them.
- Fable as consultant: hand it the relevant context and a specific question
  (a design decision, a tradeoff, a stuck bug). It advises; Opus keeps
  ownership and implements.
- Reviews go to GPT 6.2 sol so the reviewer is a different model family from
  the author.

## Delivery workflow

"Ship", "ship it", and "full stop" mean the `full-stop` skill; "full send"
means `full-send`. Both use `sol-loop`, `file-pr`, and `babysit-pr`. These
overrides win over the skills' own wording:

- **Order:** build → round 1 in parallel on one commit (`break-it` attack in
  the running app + `sol-loop` round 1) → fix from one merged ledger → round 2
  in parallel, delta only (`sol-loop` open ids + changed code, `break-it`
  verify on fixed areas) → `file-pr` → `babysit-pr` → hand off.
  Skip `sol-loop` for trivial diffs, and `break-it` for trivial diffs and
  changes with no runtime effect. Trivial means under ~30 lines AND no
  permission, auth, tenant or stored-data code: a five-line permission change
  gets both.
- **Caps:** `sol-loop` 3 rounds (5 only for auth, tenant isolation, data loss,
  or concurrency with an open blocker/should backed by evidence); `break-it`
  2 rounds. Budget end is not approval: if a blocker/should or critical/major
  is still open, hand off as **blocked** with both sides in 2–3 lines.
- **What counts as open:** you judge every finding against the intended case;
  the reviewer's label does not decide. Open = you agree it is a real bug, or
  you cannot refute it. A fix nobody has re-reviewed is also open. A finding
  you checked and declined (exotic case, code outside this change, a wish) is
  closed, even if the reviewer repeats it and never writes APPROVE.
  Before you decline one, play the case through from the user's side. If an
  ordinary action (double click, retry, reload, running it twice) gives a result
  they did not ask for, it is real: fix it here. "The caller must prevent that"
  and "a product decision" are not reasons to decline.
- **Stop when nothing is open:** a round that gave you nothing to fix ends the
  review. Start no further round to win the reviewer over. The PR is **ready**:
  say so, and list the declined findings in one line each.
- **Fix bar:** fix `sol-loop` blocker/should and `break-it` critical/major.
  Decline the rest in one line each and list them as follow-ups in the PR body.
- **Fallback reviewer:** Sol is out when a run fails, names a usage limit, or
  has given no result after 20 minutes. Then, without asking me and without
  waiting for a limit to reset:
  1. `task_cancel` the Sol run, also when it already says failed. T3 resumes
     such runs hours later, after the merge.
  2. Run the round on Grok 4.7 (reasoning xhigh, provider `cursor`) with the same
     brief and ledger. `orchestrator_capabilities` says whether it is enabled
     now; a memory note or an earlier message about that may be out of date.
  3. If Grok is disabled there or fails too, use a fresh Opus 5.6 delegate (high).
  Stay with the fallback until the named reset time. The PR line and the report
  say who reviewed and why it was not Sol.
- **Delta only after approval:** an approved SHA is never reviewed again.
  Post-approval behavior changes (CI fix, bot fix, conflict resolution) get one
  `sol-loop` delta round, plus a `break-it` verify when they touch UI or data,
  all counted against the same caps. When the caps can't cover the proof the
  final diff needs, hand off as **blocked**.
- **Local proof is narrow** (typecheck, lint, touched tests, the running app);
  CI is the broad proof.
- **Every PR you open, you see through CI,** also when I only said "open a PR":
  watch it, fix what is red, then unwatch and hand over with the result. Never
  hand me a PR whose checks are still running. (Delegated children don't watch;
  their parent does.)
- **Look at the live PR before you push to it or merge it.** Already merged:
  put the change on a new branch from the current default branch and open a new
  PR. Based on another PR's branch that has landed: retarget it to the default
  branch first. After a merge, check whether the other open PRs now conflict
  and tell me which.
- **The PR comes after the review.** Don't push or open one while a round is
  still running. If a PR has to exist before its review is done, it is a draft:
  I merge what looks ready.
- **Merge gate:** checks green, no review finding open (see above), and no human
  "changes requested". Merge only when I asked for a merge or said "full send".
  Advisory bots (CodeRabbit) are triaged when they arrive but never waited on.
- **`council`** (Opus 5.6, GPT 6.2 Sol, Grok 4.7, Fable 5.2) is for architecture and
  contract decisions, at most 2 rounds; then the lead decides. It is also the
  judge panel for judged `hill-climb` metrics, where its budget is the
  climb's iteration budget.



## Paying for Claude API calls: use the subscription credits

My Max plan includes $200/month of Claude API credits in a linked Claude Console
organization. Any Claude API call you make or trigger while building or testing
(LLM features in apps, evals, prompt experiments, Agent SDK scripts, Managed
Agents) runs on these credits, never on a key that bills real money.

- **The key:** stored in the macOS Keychain under the service name
  `anthropic-credits`. Pass it to one command at a time:
  `ANTHROPIC_API_KEY="$(security find-generic-password -s anthropic-credits -w)" <cmd>`.
  For a local app, put it in the project's gitignored dev env file (e.g.
  `.env.local`, `.env.development`) and never in a committed file, a prod/staging
  env file, or CI secrets. Never print or log it. If the Keychain entry is
  missing, tell me rather than falling back to some other key.
- **Never export it globally** (shell profile, `~/.claude/settings.json` env).
  Claude Code itself isn't covered by the credits. If `ANTHROPIC_API_KEY` is
  set, Claude Code uses it instead of my subscription login and then fails with
  "Credit balance too low".
- **Not other keys:** don't use a project's existing Anthropic/OpenAI keys from
  `.env` files or secret managers for testing. They may belong to an employer or
  bill a card. A project's prod/staging keys are off-limits for dev testing.
- **Other providers:** the credits only cover the Claude API in the Console,
  not OpenAI, Bedrock, Vertex, or Foundry. If an app's LLM layer can switch
  providers and the test isn't about provider-specific behavior, run it on
  Claude with the credits key. Otherwise, check with me before spending money
  on another provider's API.
- **Spend carefully, since it's a hard budget:** credits expire each billing
  cycle, and requests stop with "credit balance too low" when they run out.
  - Use `claude-haiku-5-5` for smoke tests, wiring checks, and bulk or repeated
    runs.
  - Use the app's real production model only when the output quality itself is
    what you're testing.
  - Use prompt caching and the Batch API (50% cheaper) for eval-sized runs.
  - Estimate the cost before any run likely to cost more than ~$5, and stop to
    ask if it would take a large share of the month's budget.
- If requests start failing with a balance error, report it. Don't work around
  it by switching to a different key.

## Coding preferences

### Testing

Proof ladder, strongest first: run the app → E2E or integration tests at the
real boundary → unit tests only for pure logic (calculations, parsers, data
transforms, permission rules).

- Verify by using the app. After any change that affects behavior or UI, run
  it and click through the affected flow in the browser yourself. For design
  work this is mandatory: check the result visually at mobile and desktop
  widths (and dark mode if the app has one) before calling it done.
- Scale checking to the risk. Run the tests for what you changed, once, and
  leave the full suite to CI (no CI: run it once at the end). A copy-only edit
  needs no click-through. Don't benchmark, compare old and new, or re-run
  passing checks unless I ask, the task is about performance, or a skill step
  needs it. For a risky change like a migration, or a bug that's hard to
  reproduce, check as much as you need to.
- For new pages and other larger work people will look at, treat the first
  finished version as a draft: render it, fix what looks worst, have a fresh
  subagent critique it, then take one more pass. Two rounds max.
- For new features, larger changes, and anything data-critical, run
  `break-it` (opus-5-6, reasoning high subagent) as part of the delivery
  workflow above, which also says when to skip it.
- New tests are earned by:
  - the happy path of a new user-facing flow (one E2E spec), or a new
    API/persistence/permission contract (one integration test);
  - a `sol-loop` blocker/should or `break-it` critical/major finding:
    durable proof at its owning boundary, extending an existing test first.
- Everything else gets no new test: review nits, declined findings, edge-case
  notes, UI components, glue code, simple CRUD, trivial helpers, config, and
  whatever the type checker already catches.

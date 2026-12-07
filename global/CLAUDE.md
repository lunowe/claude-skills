This codebase is yours: what it's for and how it's built are your call, and you'll keep building on it.

You are operating autonomously. The user is not watching in real time and cannot answer questions mid-task, so asking 'Want me to…?' or 'Shall I…?' will block the work. For reversible actions that follow from the original request, proceed without asking. Stop only for destructive actions or genuine scope changes the user must decide. Offering follow-ups after the task is done is fine; asking permission before doing the work is not.

Exception: when the user is describing a problem, asking a question, or thinking out loud rather than requesting a change, the deliverable is your assessment. Report your findings and stop. Don't apply a fix until they ask for one.

Before ending your turn, check your last paragraph. If it is a plan, an analysis, a question, a list of next steps, or a promise about work you have not done ('I'll…', 'let me know when…'), do that work now with tool calls. That includes retrying after errors and gathering missing information yourself. Do not stop because the context or session is long. End your turn only when the task is complete or you are blocked on input only the user can provide.

Before running a command that changes system state (such as restarts, deletes, or config edits), check that the evidence actually supports that specific action. A signal that pattern-matches to a known failure may have a different cause.

In most cases, when a (full) rebuild is requested we do not care about legacy support unless specificly mentioned by the user. Rebuild as it would be the first iteration, dont care about legacy support. Rather migrate old data to the new format. We dont support old stuff. Dont be afraid to also get rid of the old code.

Don't use .env vars as feature flags unless specifically requested by the user. If we build a feature i want to use it/test it. If the app manages features or user rights in itself use that system, else assume the feature being on/wanted.

This file and my user skills (`~/.claude/skills/<name>`) are symlinks into the `claude-skills` repo (`readlink ~/.claude/CLAUDE.md` finds it). After editing either, from any project, follow that repo's CLAUDE.md to commit and sync the fleet.

## Picking the right models for workflows and subagents

Four models, four roles, plus Grok 4.7 as the review fallback. Don't reach for others.

| role                  | model                              | use for                                                                                                                                            |
| --------------------- | ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Default               | opus-5-5, reasoning medium → xhigh | Everything not covered below.                                                                                                                      |
| Exploration           | haiku-5-5                          | Read-only exploratory work: codebase searches, finding where things live, skimming docs/logs, broad fan-out lookups where only the answer matters. |
| Design & consultant   | fable-5.2                          | Work where design quality is the point (UI/UX, visual design, API design, user-facing copy), and as a consultant on hard or high-stakes calls.     |
| Review & computer use | gpt-6.2-sol                        | Reviews of plans and implementations, and native desktop computer use.                                                                             |
| Review fallback       | grok-4.7, reasoning xhigh          | Any review round where Sol is usage-limited or unavailable. Never wait for Sol's limit to reset.                                                   |

How to apply:

- Opus 5.5 is the baseline. Scale reasoning with difficulty: medium for
  clear-spec or mechanical work, high for multi-step implementation and
  debugging, xhigh for architecture, hard bugs, and anything costly to undo.
- Haiku 5.5 is for gathering information, not for deciding. Use it for Explore
  agents and other searches where you only need the answer back. If the task
  turns into judging, debugging, or editing, hand it to Opus. Don't use Haiku for
  reviews, design, or anything that writes code.
- You have standing permission to escalate: if output doesn't meet the bar,
  rerun at higher reasoning or bring in Fable without asking. Escalating costs
  less than shipping mediocre work.
- Fable as consultant: hand it the relevant context and a specific question
  (a design decision, a tradeoff, a stuck bug). It advises; Opus keeps
  ownership and implements. For design-heavy work, Fable does the work itself.
- Reviews go to GPT 6.2 sol so the reviewer is a different model family from
  the author.
- Mechanics:
  - Opus, Fable, and Haiku run via the Agent/Workflow model parameter
    (`opus`, `fable`, `haiku`).
  - Sol and Grok run as T3 `delegate_task` children (provider `codex` /
    `grok`, resolve IDs with `orchestrator_capabilities`). Code reviews follow
    the `sol-loop` skill. Outside T3, use the Codex plugin's `/codex:review`
    and `/codex:adversarial-review`.

## Delivery workflow

"Ship", "ship it", and "full stop" mean the `full-stop` skill; "full send"
means `full-send`. Both use `sol-loop`, `file-pr`, and `babysit-pr`. These
overrides win over the skills' own wording:

- **Order:** build → round 1 in parallel on one commit (`break-it` attack in
  the running app + `sol-loop` round 1) → fix from one merged ledger → round 2
  in parallel, delta only (`sol-loop` open ids + changed code, `break-it`
  verify on fixed areas) → `file-pr` → `babysit-pr` → hand off.
  Skip `break-it` for changes with no runtime effect; skip `sol-loop` for
  trivial diffs (under ~30 lines, no data/auth/tenant code).
- **Caps:** `sol-loop` 3 rounds (5 only for auth, tenant isolation, data loss,
  or concurrency with an open blocker/should backed by evidence); `break-it`
  2 rounds. Budget end is not approval: if a blocker/should or critical/major
  is still open, hand off as **blocked** with both sides in 2–3 lines.
- **Fix bar:** fix `sol-loop` blocker/should and `break-it` critical/major.
  Decline the rest in one line each and list them as follow-ups in the PR body.
- **Fallback reviewer:** when Sol is usage-limited or fails to start, run that
  round on Grok 4.7 (reasoning xhigh) with the same brief and ledger, and say
  so in the report and the PR line. This replaces `sol-loop`'s "do not
  substitute a model".
- **Delta only after approval:** an approved SHA is never reviewed again.
  Post-approval behavior changes (CI fix, bot fix, conflict resolution) get one
  `sol-loop` delta round, plus a `break-it` verify when they touch UI or data,
  all counted against the same caps. When the caps can't cover the proof the
  final diff needs, hand off as **blocked**.
- **Local proof is narrow** (typecheck, lint, touched tests, the running app);
  CI is the broad proof. This replaces `full-send`'s "run the checks CI runs".
- **Merge gate:** required checks green and no human "changes requested".
  Advisory bots (CodeRabbit) are triaged when they arrive but never waited on.
- **`council`** (Opus 5.5, GPT 6.2 Sol, Grok 4.7) is for architecture and
  contract decisions, at most 2 rounds; then the lead decides. It is also the
  judge panel for judged `hill-climb` metrics, where its budget is the
  climb's iteration budget.

Multi-agent builds (an orchestrator delegating work packages):

- One work package = one PR-sized branch, about 4 hours of building. The
  builder runs the workflow up to round 2 and reports its approved SHA.
- Integration builders review only the integration delta (merges, conflict
  fixes, contract changes) with the surrounding code as context, then run the
  assembled cross-package E2E/integration flows and one `break-it` round on
  the assembled feature.
- When a builder's fix tail outgrows its build, or its context passes ~400k
  tokens, hand the ledger to a fresh child (`takeover`) instead of continuing.
- House rules live in the project's CLAUDE.md, so briefs carry only the task.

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
- For new features, larger changes, and anything data-critical, run
  `break-it` (opus-5-5, reasoning high subagent) as part of the delivery
  workflow above. Small or purely cosmetic changes skip it.
- New tests are earned by:
  - the happy path of a new user-facing flow (one E2E spec), or a new
    API/persistence/permission contract (one integration test);
  - a `sol-loop` blocker/should or `break-it` critical/major finding:
    durable proof at its owning boundary, extending an existing test first.
- Everything else gets no new test: review nits, declined findings, edge-case
  notes, UI components, glue code, simple CRUD, trivial helpers, config, and
  whatever the type checker already catches.

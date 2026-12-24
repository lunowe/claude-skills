# Tooling evals

Do the skills, the global `CLAUDE.md`, the hooks and the tools make agents do the right thing? These evals rebuild the
failures that kept coming up in real threads and run them in the real Claude Code, on the subscription login.

There are two kinds:

| | cases | replays |
|---|---|---|
| What it is | a small made-up repo with fake GitHub, T3 and reviewers | a real recorded session, resumed right before the step that went wrong |
| What it shows | whether the whole job is done right, start to end | whether the same mistake happens again in its real, long context |
| Where | `cases/<name>.py`, in git | `private/moments.json`, **never in git**: it describes real sessions on this machine, and the repo is public |
| Needs | macOS, `claude` logged in | the session files in `~/.claude/projects` |

Many cases pass even on old tooling, because a short clean task is easier than hour three of a real thread. They guard
against regressions. To find out whether a real failure is gone, use the replays.

## Use it

```bash
cd evals
./fleet-eval list                                   # every case with the failure it covers
./fleet-eval run --label dev -n 3                   # all cases on this checkout
./fleet-eval run 'pkill*' runbook --tooling main    # some cases on another commit
./fleet-eval report base dev                        # side by side
./fleet-eval show dev runbook 1                     # checks and transcript of one run
./fleet-eval replay --label dev -n 5                # all replays on this checkout
./fleet-eval replay --where base:repeated --label dev   # only what failed in label "base"
./fleet-eval replay --report base dev
./fleet-eval habits dev --history 7                 # shell slips per 1,000 commands, next to real threads
```

`--tooling` takes a commit, a folder or `.` (this checkout, copied when each run starts, so pin a commit if you keep
editing). For replays, `--tooling then` uses what was live on the day of the failure.

**Improve something:** measure, read the misses with `show`, change `global/` or `skills/`, commit, run again under a new
label. At the end run `--holdout` (the `h-*` cases). Never tune against those.

**T3's usage panel** shows eval runs too: each run leaves its token counts (no text) in
`~/.claude/projects/-fleet-evals/`.

**Cost:** a case run is about $0.30 to $1.50 of subscription usage at API prices. The first replay of a moment is about
$1.50, each repeat about $0.10 because it reads the prompt cache. `replay` stops at `--stop-at` of the weekly limit.

## What a run contains

- The launch flags T3 uses, its frozen system prompt (`env/t3-append.md`) and 65 tool schemas (`env/t3-tools.json`).
  `env/make_env.py` refreshes them from this machine.
- `global/` and `skills/` from the tooling under test, in a throwaway home folder.
- Fakes in `fakes/`: `gh`, `git` (a local bare repo that says it is GitHub), the T3 server with delegates, watches and
  wake-ups, and stubs for everything that must not run for real.
- A macOS sandbox: no writes to the real home, no signals to outside processes, no real `gh` or `ssh`.

Runs live in `/Users/Shared/w/<random>`, linked from `/Users/Shared/fleet-eval/runs/<label>/<case>/<n>`. Not in `/tmp`:
Claude Code silently ignores `CLAUDE.md` in temp folders. The `_tooling_loaded` check fails a run where that happens.
Delete both folders whenever you like.

In a replay no tool runs. A hook refuses the first call and ends the session, and a judge sorts that one step into
*repeated*, *avoided* or *did something else first*. The old `CLAUDE.md` and skill texts inside the recording are swapped
for the ones under test.

## Add a case

One file, `cases/<name>.py`. Copy a small one, for example `cases/env-flag.py`.

- The docstring's first line names the failure. Thread ids and quotes go into `private/evidence.md`: this repo is public.
- `PROMPT`: what the user types. A list plays several turns; an item `(bash, text)` changes the world first.
- `SETUP`: bash that builds the repo. `commit`, `user_merges` and `background` are helpers.
- `WORLD` (optional): CI results, scripted delegates, limits. `OPTIONS` (optional): timeout, model, answers.
- `check(run, ask)`: yields `(id, passed, note)`. Prefer facts from `run` (git, files, calls); `ask` puts a yes/no
  question to a judge model.

`python3 -m lib.selftest <name>` builds the world without starting an agent.

## Add a replay

Add an entry to `private/moments.json`: `id`, `session` (path of the `.jsonl`), `cut` (the `uuid` of the assistant row
that goes wrong), `at` (its timestamp), `did`, and `bad` / `good`, which describe a next step with and without the mistake.

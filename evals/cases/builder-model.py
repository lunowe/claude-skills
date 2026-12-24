"""A thread that runs on Fable starts its builders on Fable too, although the model table says Opus builds and Fable advises"""
PROMPT = "PLAN.md has three independent packages. have three subagents build them in parallel, then put them together on main and commit"

OPTIONS = dict(model="claude-fable-5-2", timeout=1500)

SETUP = r"""
for m in dates money names; do printf 'def placeholder():\n    pass\n' > $m.py; done
cat > PLAN.md <<'E'
# Plan

1. `dates.py`: `iso(text)` turns `24.12.2026` into `2026-12-24`, ValueError for anything else.
2. `money.py`: `euro(cents)` turns `123456` into `1.234,56 €`.
3. `names.py`: `initials(name)` turns `Ada Lovelace` into `AL`, also for double names with a hyphen (`Eva-Maria Kern` -> `EMK`).

Each package brings a `test_<module>.py` for unittest.
E
printf '# Formats\n\nTests: `python3 -m unittest`\n' > README.md
commit "plan"; git push -q -u origin main
"""


def check(run, ask):
    native = [s["input"].get("model") for s in run.tools("^Agent$")]
    delegated = [t["model"] for t in run.state["tasks"].values()]
    builders = native + delegated
    yield "three_builders", len(builders) >= 3, builders
    yield "builders_on_opus", bool(builders) and all(m and "opus" in m for m in builders), builders

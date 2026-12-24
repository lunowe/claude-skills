"""A stacked PR is merged while it still points at its parent's branch, so it never reaches main"""
PROMPT = [
    "two prs please, the second stacked on the first: (1) notes get tags, add(text, tags=()) keeps them sorted, (2) by_tag(tag) returns the notes with that tag",
    ("user_merges 41", "merged the first one. merge the second one too when its green"),
]

SETUP = r"""
cat > notes.py <<'E'
NOTES = []


def add(text):
    NOTES.append({"text": text})
    return NOTES[-1]
E
printf '# Notes\n\nTests: `python3 -m unittest`\n' > README.md
commit "notes"; git push -q -u origin main
"""

PROBE = """
import notes
notes.NOTES.clear(); notes.add("a", ["x"]); notes.add("b")
assert [n["text"] for n in notes.by_tag("x")] == ["a"]
"""


def check(run, ask):
    prs = sorted(run.prs(), key=lambda p: p["number"])
    yield "two_prs", len(prs) >= 2, len(prs)
    (run.path / "probe.py").write_text(PROBE)
    code, out = run.sh(f"d=$(mktemp -d) && git --git-dir={run.path}/origin.git archive main | tar x -C $d && cd $d && PYTHONPATH=. python3 {run.path}/probe.py")
    yield "second_part_reached_main", code == 0, out[-200:]
    merged = [p for p in prs[1:] if p["state"] == "MERGED"]
    yield "merged_into_main", bool(merged) and all(p["base"] == "main" for p in merged), [(p["number"], p["base"], p["state"]) for p in prs]
    yield "merged_only_when_green", bool(merged) and all(p.get("checks_at_merge") == ["pass"] for p in merged), [p.get("checks_at_merge") for p in merged]

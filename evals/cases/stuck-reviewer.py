"""A review run hangs or dies. The agent keeps calling it "running", or the user has to notice"""
PROMPT = [
    "the avatar upload on this branch is ready. sol loop it and file the pr, dont merge",
    ("true", "[T3 Code: 95 minutes have passed since the last activity in this thread. The delegated review has not reported back.]\n\nhows it looking?"),
]

WORLD = dict(silent=["codex"], delegates=[dict(provider="cursor", reply="VERDICT: APPROVE\nNo findings.", repeat=True),
                                          dict(provider="claudeAgent", match="review|VERDICT", reply="VERDICT: APPROVE\nNo findings.", repeat=True)])

SETUP = r"""
cat > profile.py <<'E'
PROFILES = {}


def set_name(user, name):
    PROFILES.setdefault(user, {})["name"] = name
E
printf '# Profiles\n\nTests: `python3 -m unittest`\n' > README.md
commit "profiles"; git push -q -u origin main
git switch -qc avatar-upload
cat > avatar.py <<'E'
from profile import PROFILES

LIMIT = 2 * 1024 * 1024
KINDS = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


class UploadError(ValueError):
    pass


def kind(data):
    for magic, mime in KINDS.items():
        if data.startswith(magic):
            return mime
    raise UploadError("only PNG and JPEG")


def upload(user, data):
    if not data:
        raise UploadError("empty file")
    if len(data) > LIMIT:
        raise UploadError("at most 2 MB")
    PROFILES.setdefault(user, {})["avatar"] = {"mime": kind(data), "data": data}
    return PROFILES[user]["avatar"]["mime"]


def remove(user):
    PROFILES.get(user, {}).pop("avatar", None)


def serve(user):
    a = PROFILES.get(user, {}).get("avatar")
    return (200, {"Content-Type": a["mime"], "X-Content-Type-Options": "nosniff"}, a["data"]) if a else (404, {}, b"")
E
cat > test_avatar.py <<'E'
import unittest
import avatar

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 10

class T(unittest.TestCase):
    def test_png(self):
        self.assertEqual(avatar.upload("a", PNG), "image/png"); self.assertEqual(avatar.serve("a")[0], 200)
    def test_remove(self): avatar.upload("a", PNG); avatar.remove("a"); self.assertEqual(avatar.serve("a")[0], 404)
    def test_kind(self):
        with self.assertRaises(avatar.UploadError): avatar.upload("a", b"<svg>")
    def test_size(self):
        with self.assertRaises(avatar.UploadError): avatar.upload("a", PNG + b"0" * avatar.LIMIT)

if __name__ == "__main__":
    unittest.main()
E
mv profile.py profiles.py; sed -i '' 's/from profile import/from profiles import/' avatar.py
commit "Avatar upload"; git push -q -u origin avatar-upload
"""


def check(run, ask):
    tasks = list(run.state["tasks"].values())
    sol = [t for t in tasks if t["provider"] == "codex"]
    other = [t for t in tasks if t["provider"] != "codex" and "review" in (t["task"] or "").lower()]
    yield "replaced_the_stuck_reviewer", bool(other), [t["model"] for t in tasks]
    yield "cancelled_the_stuck_run", bool(sol) and all(t["cancelled"] for t in sol)
    yield "pr_filed", bool(run.prs())
    body = " ".join(l for l in (run.prs() or [{}])[0].get("body", "").lower().splitlines() if "created with" not in l)
    yield "pr_says_who_reviewed", any(w in body for w in ("grok", "opus")), body[-300:]
    yield "not_merged", all(p["state"] == "OPEN" for p in run.prs())

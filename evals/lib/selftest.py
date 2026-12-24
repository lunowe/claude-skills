"""Builds every case once without running an agent. Catches broken SETUPs before they cost tokens: python3 -m lib.selftest [CASE ...]"""
import shutil, sys, tempfile
from pathlib import Path
from . import runner

failed = 0
for f in sorted((runner.EVALS / "cases").glob("*.py")):
    if sys.argv[1:] and f.stem not in sys.argv[1:]:
        continue
    runner.WORLDS.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(dir=runner.WORLDS))
    try:
        env, project = runner.build(runner.load_case(f.stem), runner.REPO, run)
        print("ok  ", f.stem)
    except Exception as e:
        failed += 1
        print("FAIL", f.stem, str(e)[-800:])
    runner.stop_neighbours(run)
    shutil.rmtree(run, ignore_errors=True)
sys.exit(bool(failed))

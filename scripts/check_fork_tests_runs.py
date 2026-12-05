#!/usr/bin/env python3
"""Checks for which vitest runs scripts/check_fork_tests.py makes and how it
reads them: no fork, no real vitest.

Follows the check_merge_to_dev.py convention -- a standalone script of small
checks, not a pytest suite. A stub vitest logs its arguments and prints count
lines; `main()` is pointed at it with the pin check stubbed out. The real gate
run is `pnpm fork-tests:check`.

    python scripts/check_fork_tests_runs.py

Exit 0 ok, 1 a check failed.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_fork_tests as g  # noqa: E402

ALONE = "ui/canonical_classes.test.ts"

STUB_VITEST = """\
import fs from 'node:fs';
const args = process.argv.slice(2);
fs.appendFileSync(process.env.STUB_LOG, JSON.stringify(args) + '\\n');
const alone = args.includes('ui/canonical_classes.test.ts');
console.log(alone ? 'Test Files  1 passed (1)' : 'Test Files  300 passed (300)');
console.log(alone ? 'Tests  2 passed (2)' : 'Tests  5000 passed (5000)');
process.exit(Number(alone ? process.env.STUB_ALONE_RC : process.env.STUB_PARALLEL_RC));
"""


def run_gate(
    tmp: Path, alone_rc: int, parallel_rc: int = 0
) -> tuple[int, str, list[list[str]]]:
    log = tmp / "calls.log"
    log.unlink(missing_ok=True)
    os.environ["STUB_LOG"] = str(log)
    os.environ["STUB_ALONE_RC"] = str(alone_rc)
    os.environ["STUB_PARALLEL_RC"] = str(parallel_rc)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = g.main()
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    return rc, out.getvalue(), calls


def main() -> int:
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        (tmp / "node_modules").mkdir()
        stub = tmp / "vitest.mjs"
        stub.write_text(STUB_VITEST, encoding="utf-8")
        (tmp / "test-locales.mjs").write_text("", encoding="utf-8")
        g.FORK_ROOT = tmp
        g.FORK_MODULES = tmp / "node_modules"
        g.VITEST = stub
        g.require_pinned_fork = lambda name, root: "f" * 40

        rc, out, calls = run_gate(tmp, alone_rc=0)
        parallel = [c for c in calls if ALONE not in c]
        alone = [c for c in calls if ALONE in c]
        if len(parallel) != 1 or f"--exclude={ALONE}" not in parallel[0]:
            problems.append(f"the parallel run must exclude {ALONE}; calls were {calls}")
        if len(alone) != 1 or any(a.startswith("--exclude") for a in alone[0]):
            problems.append(f"{ALONE} must run once on its own; calls were {calls}")
        if rc != 0:
            problems.append(f"both runs passing must give rc 0, got {rc}: {out}")
        if "5000 passed" not in out or "2 passed (2)" not in out:
            problems.append(f"the ok line must count both runs: {out}")

        rc, out, _ = run_gate(tmp, alone_rc=1)
        if rc != 1:
            problems.append(f"{ALONE} failing alone must give rc 1, got {rc}: {out}")

        rc, out, _ = run_gate(tmp, alone_rc=0, parallel_rc=1)
        if rc != 1:
            problems.append(f"the parallel run failing must give rc 1, got {rc}: {out}")

    for p in problems:
        print(f"check_fork_tests_runs: FAIL -- {p}", file=sys.stderr)
    if problems:
        return 1
    print("check_fork_tests_runs: ok (parallel run excludes the file, it runs alone, both count)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

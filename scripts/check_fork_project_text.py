#!/usr/bin/env python3
"""Fail when the Upgrades tab's files in the fork carry this project's own text.

The tab goes to wowsims/tbc-new as a pull request. The owner, on 2026-12-01:
"ticket numbers and "the fork" have no place in the code whatosever." This
reads every tracked file the tab added in `vendor/tbc-new-fork` and fails on a
ticket reference ("ticket 899", "tickets 897, 898", "ticket #12") or on the
words "the fork".

Skips cleanly (exit 0) when vendor/tbc-new-fork is absent, like the other fork
checks; scripts/verify_fork_guard.mjs decides whether an absent fork is allowed.

    python scripts/check_fork_project_text.py
    python scripts/check_fork_project_text.py --self-test
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORK_ROOT = ROOT / "vendor/tbc-new-fork"

# The files the tab added; every other fork file is wowsims' own.
TAB_PATHSPECS = (
    "ui/features/upgrades",
    "ui/app/tabs/UpgradesTabBody*",
    "assets/locales/en/upgrades.json",
    "schemas/upgrades.schema.json",
)

PROJECT_TEXT = re.compile(r"\btickets?\s*#?\d|\bthe fork\b", re.IGNORECASE)


def find_project_text(rel_path: str, text: str) -> list[str]:
    return [
        f"{rel_path}:{n}: {line.strip()}"
        for n, line in enumerate(text.splitlines(), start=1)
        if PROJECT_TEXT.search(line)
    ]


def tab_files(fork_root: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(fork_root), "ls-files", "-z", "--", *TAB_PATHSPECS],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [p for p in out.split("\0") if p]


def main(fork_root: Path = FORK_ROOT, out=sys.stdout, err=sys.stderr) -> int:
    if not (fork_root / ".git").exists():
        print(f"fork project-text check skipped: {fork_root} is absent", file=out)
        return 0
    files = tab_files(fork_root)
    hits = [
        hit
        for rel in files
        for hit in find_project_text(rel, (fork_root / rel).read_text(encoding="utf-8", errors="replace"))
    ]
    if hits:
        print("The Upgrades tab's fork files name a ticket or \"the fork\":", file=err)
        for hit in hits:
            print(f"  {hit}", file=err)
        return 1
    print(f"fork project-text check ok: {len(files)} tab files name no ticket and not \"the fork\"", file=out)
    return 0


# --- self-test -------------------------------------------------------------


def _expect(cond: bool, what: str) -> None:
    if not cond:
        raise AssertionError(what)


def test_ticket_references_are_found() -> None:
    for line in ("// ticket 899", "(tickets 897, 898)", "Ticket #12 says", "see ticket\t530"):
        _expect(find_project_text("a.ts", line) != [], f"missed {line!r}")


def test_the_fork_is_found_in_any_case() -> None:
    for line in ("as the fork does", "The Fork's tsconfig", "the fork’s copy"):
        _expect(find_project_text("a.ts", line) != [], f"missed {line!r}")


def test_ordinary_text_passes() -> None:
    for line in ("1042 entries", "forkSha: string", "a fork of the item", "ticketed"):
        _expect(find_project_text("a.ts", line) == [], f"flagged {line!r}")


def test_a_hit_names_its_file_and_line() -> None:
    got = find_project_text("ui/features/upgrades/x.ts", "ok\n// ticket 5: why\n")
    _expect(got == ["ui/features/upgrades/x.ts:2: // ticket 5: why"], f"got {got!r}")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _fork_with(files: dict[str, str]) -> Path:
    repo = Path(tempfile.mkdtemp(prefix="project-text-selftest-"))
    _git(repo, "init", "-q")
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    _git(repo, "add", "-A")
    return repo


def _run(fork_root: Path) -> tuple[int, str]:
    import io

    o, e = io.StringIO(), io.StringIO()
    return main(fork_root, out=o, err=e), o.getvalue() + e.getvalue()


def test_main_fails_on_a_tab_file_only() -> None:
    fork = _fork_with(
        {
            "ui/features/upgrades/run.ts": "// the fork runs it\n",
            "ui/app/tabs/UpgradesTabBody.tsx": "// ticket 1\n",
            "assets/locales/en/upgrades.json": "{}\n",
            "ui/app/SimTabsSection.tsx": "// ticket 2 in a wowsims file\n",
            "assets/locales/de/upgrades.json": '{"a": "ticket 3"}\n',
        }
    )
    rc, text = _run(fork)
    _expect(rc == 1, f"rc {rc}")
    _expect("ui/features/upgrades/run.ts:1" in text, text)
    _expect("UpgradesTabBody.tsx:1" in text, text)
    _expect("SimTabsSection" not in text and "locales/de" not in text, text)


def test_main_passes_a_clean_tab() -> None:
    fork = _fork_with({"ui/features/upgrades/run.ts": "// runs each candidate\n"})
    rc, text = _run(fork)
    _expect(rc == 0, f"rc {rc}: {text}")


def test_main_skips_when_the_fork_is_absent() -> None:
    rc, text = _run(Path(tempfile.gettempdir()) / "no-such-fork-project-text")
    _expect(rc == 0, f"rc {rc}: {text}")


TESTS = [
    test_ticket_references_are_found,
    test_the_fork_is_found_in_any_case,
    test_ordinary_text_passes,
    test_a_hit_names_its_file_and_line,
    test_main_fails_on_a_tab_file_only,
    test_main_passes_a_clean_tab,
    test_main_skips_when_the_fork_is_absent,
]


def self_test() -> int:
    failed = 0
    for t in TESTS:
        try:
            t()
        except Exception as e:  # a crash is a failure too
            failed += 1
            print(f"  FAIL {t.__name__}: {e}", file=sys.stderr)
    if failed:
        print(f"check_fork_project_text.py self-test: {failed} of {len(TESTS)} failed", file=sys.stderr)
        return 1
    print(f"check_fork_project_text.py self-test ok ({len(TESTS)} tests)")
    return 0


if __name__ == "__main__":
    sys.exit(self_test() if sys.argv[1:] == ["--self-test"] else main())

#!/usr/bin/env python3
"""Fail when the Upgrades tab's files in the fork carry this project's own text.

The tab goes to wowsims/tbc-new as a pull request. The owner, on 2026-12-01:
"ticket numbers and "the fork" have no place in the code whatosever." This
reads every tracked file the tab added in `vendor/tbc-new-fork` and fails on a
ticket reference ("ticket 899", "tickets 897, 898", "ticket #12", "ticket: 899",
"(#899)"), on "the fork", "this fork" or "our fork", on a fork commit
("fork 6379f9c44"), or on the clone's folder name "tbc-new-fork".

It reads one line at a time, so a phrase split across a line break passes. It
does not check that a "pin" names a wowsims commit; the bundled EP-weight
copies' pins are wowsims commits since their sources were re-pinned
(docs/fork-provenance/data.md).

Skips cleanly (exit 0) when vendor/tbc-new-fork is absent, like the other fork
checks; scripts/verify_fork_guard.mjs decides whether an absent fork is allowed.
Refuses (exit 2) when the clone is not at the pinned commit (scripts/_fork_gate.py).

    python scripts/check_fork_project_text.py
    python scripts/check_fork_project_text.py --self-test
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _fork_gate import FORK_ROOT, LOCK_PATH, ForkGateError, require_pinned_fork  # noqa: E402

CHECK_NAME = "fork project-text check"

# The files the tab added; every other fork file is wowsims' own.
TAB_PATHSPECS = (
    "ui/features/upgrades",
    "ui/app/tabs/UpgradesTabBody*",
    "assets/locales/en/upgrades.json",
    "schemas/upgrades.schema.json",
)

PROJECT_TEXT = re.compile(
    r"\btickets?\b[\s:#-]*\d"
    r"|\(#\d+\)"
    r"|\b(?:the|this|our)\s+forks?\b"
    r"|\bfork\s+[0-9a-f]{7,40}\b"
    r"|\btbc-new-fork\b",
    re.IGNORECASE,
)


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


def main(fork_root: Path = FORK_ROOT, lock_path: Path = LOCK_PATH, out=sys.stdout, err=sys.stderr) -> int:
    if not (fork_root / ".git").exists():
        print(f"{CHECK_NAME} skipped: {fork_root} is absent", file=out)
        return 0
    try:
        require_pinned_fork(CHECK_NAME, fork_root, lock_path)
    except ForkGateError as e:
        print(e.message, file=err)
        return 2
    files = tab_files(fork_root)
    hits = [
        hit
        for rel in files
        for hit in find_project_text(rel, (fork_root / rel).read_text(encoding="utf-8", errors="replace"))
    ]
    if hits:
        print("The Upgrades tab's fork files name a ticket or the fork:", file=err)
        for hit in hits:
            print(f"  {hit}", file=err)
        return 1
    print(f"{CHECK_NAME} ok: {len(files)} tab files name no ticket and not the fork", file=out)
    return 0


# --- self-test -------------------------------------------------------------


def _expect(cond: bool, what: str) -> None:
    if not cond:
        raise AssertionError(what)


def test_ticket_references_are_found() -> None:
    for line in (
        "// ticket 899",
        "(tickets 897, 898)",
        "Ticket #12 says",
        "see ticket\t530",
        "ticket: 899",
        "Ticket-899",
        "fixed in (#899)",
    ):
        _expect(find_project_text("a.ts", line) != [], f"missed {line!r}")


def test_the_fork_is_found_in_any_case() -> None:
    for line in (
        "as the fork does",
        "The Fork's tsconfig",
        "the fork’s copy",
        "the  fork",
        "the forks",
        "this fork",
        "our fork",
        "(fork 6379f9c44)",
        '"source": "tbc-new-fork ui/specs/druid/balance/presets.ts PreRaidEPWeights",',
        "TBC-New-Fork",
    ):
        _expect(find_project_text("a.ts", line) != [], f"missed {line!r}")


def test_ordinary_text_passes() -> None:
    for line in (
        "1042 entries",
        "forkSha: string",
        "a fork of the item",
        "ticketed",
        "color: #123456",
        "fork()",
        '"source": "wowsims/tbc-new ui/specs/druid/feralcat/presets.ts P1_EP_PRESET",',
    ):
        _expect(find_project_text("a.ts", line) == [], f"flagged {line!r}")


def test_a_hit_names_its_file_and_line() -> None:
    got = find_project_text("ui/features/upgrades/x.ts", "ok\n// ticket 5: why\n")
    _expect(got == ["ui/features/upgrades/x.ts:2: // ticket 5: why"], f"got {got!r}")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


_TEMP_DIRS: list[Path] = []


def _fork_with(files: dict[str, str]) -> Path:
    """A committed temp repo; `_run` pins it at its HEAD unless given a lock."""
    repo = Path(tempfile.mkdtemp(prefix="project-text-selftest-"))
    _TEMP_DIRS.append(repo)
    _git(repo, "init", "-q")
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    return repo


def _run(fork_root: Path, lock_path: Path | None = None) -> tuple[int, str]:
    import io

    if lock_path is None:
        lock_dir = Path(tempfile.mkdtemp(prefix="project-text-lock-"))
        _TEMP_DIRS.append(lock_dir)
        lock_path = lock_dir / "lock.json"
        head = subprocess.run(["git", "-C", str(fork_root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        lock_path.write_text(f'{{"commit": "{head}"}}', encoding="utf-8")
    o, e = io.StringIO(), io.StringIO()
    return main(fork_root, lock_path, out=o, err=e), o.getvalue() + e.getvalue()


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


def test_main_refuses_a_fork_not_at_the_pin() -> None:
    fork = _fork_with({"ui/features/upgrades/run.ts": "// runs each candidate\n"})
    lock = fork.parent / f"{fork.name}-lock.json"
    _TEMP_DIRS.append(lock)
    lock.write_text('{"commit": "0000000000000000000000000000000000000000"}', encoding="utf-8")
    rc, text = _run(fork, lock)
    _expect(rc == 2, f"rc {rc}: {text}")
    _expect("pins 0000000" in text, text)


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
    test_main_refuses_a_fork_not_at_the_pin,
    test_main_skips_when_the_fork_is_absent,
]


def self_test() -> int:
    failed = 0
    try:
        for t in TESTS:
            try:
                t()
            except Exception as e:  # a crash is a failure too
                failed += 1
                print(f"  FAIL {t.__name__}: {e}", file=sys.stderr)
    finally:
        for path in _TEMP_DIRS:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                path.unlink(missing_ok=True)
    if failed:
        print(f"check_fork_project_text.py self-test: {failed} of {len(TESTS)} failed", file=sys.stderr)
        return 1
    print(f"check_fork_project_text.py self-test ok ({len(TESTS)} tests)")
    return 0


if __name__ == "__main__":
    sys.exit(self_test() if sys.argv[1:] == ["--self-test"] else main())

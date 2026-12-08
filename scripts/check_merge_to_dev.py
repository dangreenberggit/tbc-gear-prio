#!/usr/bin/env python3
"""Checks for the pure logic in scripts/merge_to_dev.py, plus checks on
throwaway git repos under the temp folder: one runs `has_changes`, and the
`_Scratch` ones run both forms of merge-to-dev with `--no-verify` (ticket 733).

Follows the check_worktree_pair.py convention -- a standalone script of
small checks, not a pytest suite (this repo has no pytest infra). The git
half of `pnpm merge-to-dev <branch>` is tested by live runs in a scratch
clone, recorded in docs/reviews/feat-merge-to-dev-arg.md.

    python scripts/check_merge_to_dev.py

Exit 0 ok, 1 a check failed.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import merge_to_dev as m  # noqa: E402


def check_porcelain_reads_paths_and_rename_sources() -> list[str]:
    """`git status --porcelain -z` puts a rename's old path in its own
    NUL-separated field after the new one; both paths are dirty."""
    text = " M a.txt\0R  new.md\0old.md\0?? notes/x.md\0!! dist/y.js\0"
    got = m.parse_porcelain_z(text)
    want = [(" M", "a.txt"), ("R ", "new.md"), ("R ", "old.md"), ("??", "notes/x.md"), ("!!", "dist/y.js")]
    if got != want:
        return [f"parse_porcelain_z gave {got}, want {want}"]
    return []


def check_unrelated_dirty_files_do_not_block() -> list[str]:
    entries = [(" M", ".scratch/handoffs/note.md"), ("??", "scratch.txt")]
    got = m.merge_blockers(entries, {"scripts/merge_to_dev.py", "docs/x.md"})
    if got:
        return [f"unrelated dirty files must not block, got {got}"]
    return []


def check_dirty_file_the_merge_touches_blocks() -> list[str]:
    entries = [(" M", "docs/x.md"), ("??", "docs/new.md"), (" M", "other.md")]
    got = m.merge_blockers(entries, {"docs/x.md", "docs/new.md"})
    want = ["docs/x.md (modified, and the merge changes it)", "docs/new.md (untracked, and the merge writes it)"]
    if got != want:
        return [f"merge_blockers gave {got}, want {want}"]
    return []


def check_staged_change_blocks_anywhere() -> list[str]:
    """git merge refuses when the index differs from HEAD, and a merge
    commit would otherwise record the staged change too."""
    got = m.merge_blockers([("M ", "unrelated.md"), ("A ", "new.md")], {"docs/x.md"})
    want = ["unrelated.md (staged; the merge commit would record it)", "new.md (staged; the merge commit would record it)"]
    if got != want:
        return [f"merge_blockers gave {got}, want {want}"]
    return []


def check_ignored_files_never_block() -> list[str]:
    """git overwrites ignored files on merge, and today's clean check does
    not count them either."""
    got = m.merge_blockers([("!!", "dist/y.js")], {"dist/y.js"})
    if got:
        return [f"ignored files must not block, got {got}"]
    return []


def check_touched_paths_match_whatever_the_case() -> list[str]:
    """Windows checkouts are case-insensitive, so `Docs/X.md` dirty and
    `docs/x.md` merged are the same file. Refusing on a case variant is
    the safe side."""
    got = m.merge_blockers([(" M", "Docs/X.md")], {"docs/x.md"})
    if len(got) != 1:
        return [f"a case variant of a touched path must block, got {got}"]
    return []


def check_untracked_devices_are_not_work() -> list[str]:
    """The agent sandbox mounts /dev/null over denied paths that do not
    exist, and git lists each one as untracked (ticket 709). git cannot
    track a device, so the clean-tree checks must not count it; a tracked
    path that turned into a device is still a change."""
    devices = {".bashrc", ".claude/settings.local.json", "dev-typechange"}
    entries = [
        ("??", ".bashrc"),
        ("??", ".claude/settings.local.json"),
        ("??", "notes.md"),
        (" M", "a.txt"),
        (" T", "dev-typechange"),
    ]
    got = m.real_changes(entries, lambda p: p in devices)
    want = [("??", "notes.md"), (" M", "a.txt"), (" T", "dev-typechange")]
    if got != want:
        return [f"real_changes gave {got}, want {want}"]
    return []


def check_device_test_reads_the_file_type() -> list[str]:
    if os.name != "posix":
        return []
    problems = []
    if not m.is_device(Path("/dev/null")):
        problems.append("/dev/null must count as a device")
    if m.is_device(Path(__file__)):
        problems.append(f"{__file__} must not count as a device")
    if m.is_device(Path(__file__).with_name("no-such-file-709")):
        problems.append("a missing path must not count as a device")
    return problems


def check_empty_sandbox_stubs_are_not_work() -> list[str]:
    """Outside the sandbox its mount points are plain empty files, so the
    owner's terminal saw 17 of them as untracked (ticket 713). Only an
    empty file at a known stub path is skipped: a new empty file elsewhere,
    such as a `.gitkeep`, can be the change itself."""
    problems = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".claude").mkdir()
        (root / "docs").mkdir()
        (root / ".vscode").mkdir()
        for empty in (".bashrc", ".claude/settings.local.json", "docs/.gitkeep", "notes.md"):
            (root / empty).write_bytes(b"")
        (root / ".mcp.json").write_text("{}\n")
        want = {
            ".bashrc": True,
            ".claude/settings.local.json": True,
            "docs/.gitkeep": False,
            "notes.md": False,
            ".mcp.json": False,
            ".vscode": False,
            ".zshrc": False,
        }
        for rel, expected in want.items():
            got = m.holds_no_work(root, rel)
            if got != expected:
                problems.append(f"holds_no_work({rel!r}) gave {got}, want {expected}")
    if os.name == "posix" and not m.holds_no_work(Path("/"), "dev/null"):
        problems.append("a device must hold no work at any path (ticket 709)")
    return problems


def check_clean_tree_check_skips_stubs_in_a_real_repo() -> list[str]:
    """`has_changes` is what the merge runs, so drive it through git: the
    stubs alone are clean, and one more empty file is not.

    git hooks export GIT_DIR and friends, and `pnpm verify` runs from the
    pre-push hook; left set, they would point both this check's git calls
    and `has_changes` at the real checkout.
    """
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("GIT_")}
    try:
        return _stub_repo_problems()
    finally:
        os.environ.update(saved)


def _stub_repo_problems() -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".claude").mkdir()
        (root / ".claude" / "tracked.md").write_text("x\n")

        def git(*args: str) -> None:
            subprocess.run(
                ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                cwd=root,
                check=True,
                capture_output=True,
                env=_scratch_env(),
            )

        git("init", "-q")
        git("add", ".")
        git("commit", "-q", "-m", "init")
        for stub in m.SANDBOX_STUBS:
            (root / stub).write_bytes(b"")
        if m.has_changes(root):
            return ["has_changes counts the empty sandbox stubs as work"]
        (root / "notes.md").write_bytes(b"")
        if not m.has_changes(root):
            return ["has_changes skips an empty notes.md, which can be work"]
    return []


def check_named_merge_runs_only_on_dev() -> list[str]:
    problems = []
    if m.named_mode_problem("dev", "feat/x") is not None:
        problems.append(f"dev -> feat/x must be allowed: {m.named_mode_problem('dev', 'feat/x')}")
    for current, target in (("feat/y", "feat/x"), ("main", "feat/x"), ("dev", "dev"), ("dev", "main")):
        if m.named_mode_problem(current, target) is None:
            problems.append(f"{current} -> {target} must be refused")
    return problems


def check_gate_run_keeps_every_flag() -> list[str]:
    """The branch's checkout runs the gates, so each flag the owner gave
    must reach it; a real run asks for the gates without the merge, at the
    tip the caller will merge."""
    problems = []
    real = m.gate_argv(
        "py", "s.py", check_only=False, no_verify=True, ack_open_blockers=True, expect_head="abc123"
    )
    if real != ["py", "s.py", "--gates-only", "--expect-head", "abc123", "--no-verify", "--ack-open-blockers"]:
        problems.append(f"real run argv {real}")
    check = m.gate_argv(
        "py", "s.py", check_only=True, no_verify=False, ack_open_blockers=False, expect_head=None
    )
    if check != ["py", "s.py", "--check-only"]:
        problems.append(f"check-only argv {check}")
    return problems


def check_layout_advance_asks_for_a_commit_and_runs_no_git() -> list[str]:
    """A green layout gate that advances the lock stops the run and names the
    commit to make, and runs no git: `git add` cannot write a pair's index
    from an agent sandbox (merge log of 2026-12-07,
    .scratch/merge-to-dev-tab-page-ep.txt in the main folder)."""
    calls: list[list[str]] = []
    real_run = m.run
    m.run = lambda cmd, **kwargs: calls.append(cmd)
    err = io.StringIO()
    code = None
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            m.refuse_uncommitted_layout_baseline(m.ROOT / m.LAYOUT_LOCK, "ab" * 32)
    except SystemExit as exit_:
        code = exit_.code
    finally:
        m.run = real_run
    problems = []
    if code in (None, 0):
        problems.append(f"want a nonzero exit, got {code!r}")
    if calls:
        problems.append(f"want no commands, ran {calls}")
    text = err.getvalue()
    for want in (f"pnpm wt:commit {m.ROOT.name}", m.LAYOUT_LOCK, "again"):
        if want not in text:
            problems.append(f"want {want!r} in the message: {text!r}")
    return problems


# The scripts `merge_to_dev.py` imports, directly or through a sibling.
_GATE_SCRIPTS = (
    "merge_to_dev.py",
    "check_merge_ready.py",
    "gate_copy.py",
    "check_layout_gate.py",
    "check_tab_fixtures.py",
    "worktree_pair.py",
)
_EMPTY_REVIEW = "## Disposition\n\n| ID | Axis | Disposition | Ticket / note |\n| --- | --- | --- | --- |\n"


def _scratch_env() -> dict[str, str]:
    """The environment for git and the gate scripts in a throwaway repo.
    `pnpm verify` runs from the pre-push hook, whose GIT_DIR and friends
    would point git at the real checkout."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class _Scratch:
    """A throwaway repo whose `main` folder has `dev` checked out, with this
    folder's gate scripts and `packages/x.ts`. Its config turns hooks off and
    sets an identity, so the gate scripts' own git calls work in it too."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.main = tmp / "main"
        here = Path(__file__).resolve().parent
        for name in _GATE_SCRIPTS:
            self.write(self.main, f"scripts/{name}", (here / name).read_text(encoding="utf-8"))
        self.write(self.main, "packages/x.ts", "export const x = 1;\n")
        self.write(self.main, ".gitignore", "__pycache__/\n")
        self.git(self.main, "init", "-q", "-b", "dev")
        hooks = tmp / "no-hooks"
        hooks.mkdir()
        for key, value in (
            ("core.hooksPath", hooks.as_posix()),
            ("user.name", "t"),
            ("user.email", "t@t"),
            ("commit.gpgsign", "false"),
        ):
            self.git(self.main, "config", key, value)
        self.commit(self.main, "base")

    def git(self, cwd: Path, *args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
            env=_scratch_env(),
        ).stdout.strip()

    @staticmethod
    def write(cwd: Path, rel: str, text: str) -> None:
        path = cwd / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")

    def commit(self, cwd: Path, message: str) -> None:
        self.git(cwd, "add", "-A")
        self.git(cwd, "commit", "-q", "-m", message)

    def branch(self, name: str, start: str = "dev") -> Path:
        """A worktree with new branch `name` checked out."""
        wt = self.tmp / name.replace("/", "-")
        self.git(self.main, "worktree", "add", "-q", "-b", name, str(wt), start)
        return wt

    def merge_to_dev(self, cwd: Path, *argv: str) -> tuple[int, str]:
        """Run the copy of merge_to_dev.py in `cwd` with --no-verify."""
        out = subprocess.run(
            [sys.executable, str(cwd / "scripts" / "merge_to_dev.py"), *argv, "--no-verify"],
            cwd=cwd, capture_output=True, text=True, env=_scratch_env(),
        )
        return out.returncode, out.stdout + out.stderr

    def merge_ready(self, cwd: Path, *argv: str) -> tuple[int, str]:
        """Run `pnpm merge-ready`'s command, the copy of check_merge_ready.py
        in `cwd`, as a CLI."""
        out = subprocess.run(
            [sys.executable, str(cwd / "scripts" / "check_merge_ready.py"), *argv],
            cwd=cwd, capture_output=True, text=True, env=_scratch_env(),
        )
        return out.returncode, out.stdout + out.stderr

    def own_copy_only(self, cwd: Path) -> tuple[int, str]:
        """Run `check()` of the copy of check_merge_ready.py in `cwd` alone,
        without dev's copy."""
        code = (
            "import sys; sys.path.insert(0, 'scripts'); import check_merge_ready as c; "
            "raise SystemExit(c.check())"
        )
        out = subprocess.run(
            [sys.executable, "-c", code], cwd=cwd, capture_output=True, text=True,
            env=_scratch_env(),
        )
        return out.returncode, out.stdout + out.stderr

    def widen_the_gate(self, wt: Path) -> None:
        """Edit `wt`'s copy of check_merge_ready.py so that a branch changing
        `packages/` and `scripts/` needs no review file: both go on
        TOOLING_PATHS, and check_merge_ready.py and merge_to_dev.py come off
        GATE_PATHS."""
        gate = wt / "scripts" / "check_merge_ready.py"
        text = gate.read_text(encoding="utf-8")
        edited = text.replace(
            "TOOLING_PATHS = (\n", 'TOOLING_PATHS = (\n    "packages/",\n    "scripts/",\n', 1
        ).replace(
            'GATE_PATHS = (\n    "scripts/check_merge_ready.py",\n    "scripts/merge_to_dev.py",\n',
            "GATE_PATHS = (\n",
            1,
        )
        if edited.count('"packages/"') != text.count('"packages/"') + 1 or (
            edited.count('"scripts/merge_to_dev.py",') != text.count('"scripts/merge_to_dev.py",') - 1
        ):
            raise AssertionError("test setup: TOOLING_PATHS or GATE_PATHS has moved")
        self.write(wt, "scripts/check_merge_ready.py", edited)

    def advance_the_layout_lock(self, wt: Path) -> None:
        """Edit `wt`'s copy of check_layout_gate.py so its run passes and
        advances the lock, as a green measured run does."""
        own = (wt / "scripts" / "check_layout_gate.py").read_text(encoding="utf-8")
        stub = (
            "\ndef run(on_baseline_advanced=None, **kwargs):\n"
            "    if on_baseline_advanced is not None:\n"
            "        on_baseline_advanced(LOCK_PATH, 'ab' * 32)\n"
            "    return 0\n\n\nif __name__ == \"__main__\":"
        )
        self.write(wt, "scripts/check_layout_gate.py", own.replace('\nif __name__ == "__main__":', stub, 1))

    def skip_devs_copy(self, wt: Path) -> None:
        """Edit `wt`'s copy of merge_to_dev.py so it never runs dev's copy."""
        own = (wt / "scripts" / "merge_to_dev.py").read_text(encoding="utf-8")
        stub = '\ndef merge_ready_at(*args, **kwargs):\n    return 0\n\n\nif __name__ == "__main__":'
        self.write(wt, "scripts/merge_to_dev.py", own.replace('\nif __name__ == "__main__":', stub, 1))


def _refused(label: str, rc: int, out: str, want: str) -> list[str]:
    if rc != 0 and want in out:
        return []
    return [f"{label}: want a refusal naming {want!r}; rc={rc} {out[-400:]!r}"]


def _passed(label: str, rc: int, out: str) -> list[str]:
    return [] if rc == 0 else [f"{label}: want rc 0; rc={rc} {out[-400:]!r}"]


def check_branch_cannot_exempt_itself_by_editing_the_gate() -> list[str]:
    """Ticket 733: a branch widens its copy of the gate (`widen_the_gate`)
    and edits a product file, with no review file. Its own copy then needs
    no review file; both forms of merge-to-dev must still refuse, because
    they also run dev's copy. A second branch also makes its own
    merge_to_dev.py skip dev's copy: the named form, which is dev's
    merge_to_dev.py, must still refuse it. The no-branch form runs that
    edited file, so nothing is asserted there. With a review file, both
    forms pass."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/widen")
        s.widen_the_gate(wt)
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "widen")
        rc, out = s.own_copy_only(wt)
        if rc != 0 or "review not required" not in out:
            return [f"test setup: the branch's own copy should exempt it: {out[-300:]!r}"]
        problems = []
        forms = (("named form", s.main, ("chore/widen",)), ("no-branch form", wt, ()))
        for label, cwd, argv in forms:
            rc, out = s.merge_to_dev(cwd, *argv, "--check-only")
            problems += _refused(label, rc, out, "missing review")
        door = s.branch("chore/widen-door", "chore/widen")
        s.skip_devs_copy(door)
        s.commit(door, "skip dev's copy")
        rc, out = s.merge_to_dev(s.main, "chore/widen-door", "--check-only")
        problems += _refused("named form, own merge_to_dev.py edited", rc, out, "missing review")
        s.write(wt, "docs/reviews/chore-widen.md", _EMPTY_REVIEW)
        s.commit(wt, "review")
        for label, cwd, argv in forms:
            rc, out = s.merge_to_dev(cwd, *argv, "--check-only")
            problems += _passed(f"{label} with its review file", rc, out)
        return problems


def check_real_named_run_runs_devs_copy_after_merging_dev() -> list[str]:
    """A real named run, with dev ahead of the branch, so it first merges dev
    into the branch. The branch widens its gate and skips dev's copy in its
    own merge_to_dev.py, so only the caller's call to dev's copy can refuse
    it. Refused with no review file and dev not moved; merged with one."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/door")
        s.widen_the_gate(wt)
        s.skip_devs_copy(wt)
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "widen and skip dev's copy")
        s.write(s.main, "packages/y.ts", "export const y = 1;\n")
        s.commit(s.main, "dev moves on")
        dev_before = s.git(s.main, "rev-parse", "refs/heads/dev")
        rc, out = s.merge_to_dev(s.main, "chore/door")
        problems = _refused("real named run, no review file", rc, out, "missing review")
        if s.git(s.main, "rev-parse", "refs/heads/dev") != dev_before:
            problems.append("a refused real named run moved dev")
        s.write(wt, "docs/reviews/chore-door.md", _EMPTY_REVIEW)
        s.commit(wt, "review")
        rc, out = s.merge_to_dev(s.main, "chore/door")
        problems += _passed("real named run with its review file", rc, out)
        if s.git(s.main, "rev-parse", "dev^{tree}") != s.git(s.main, "rev-parse", "chore/door^{tree}"):
            problems.append("after a real named run, dev's tree is not the branch's")
        return problems


def check_layout_advance_stops_a_real_run_but_not_a_check() -> list[str]:
    """A layout gate that advances the lock stops a real named run before
    dev moves, and lets a --check-only run through."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/tab")
        s.advance_the_layout_lock(wt)
        s.write(wt, "docs/reviews/chore-tab.md", _EMPTY_REVIEW)
        s.commit(wt, "a tab change")
        dev_before = s.git(s.main, "rev-parse", "refs/heads/dev")
        rc, out = s.merge_to_dev(s.main, "chore/tab")
        problems = _refused("real run, lock advanced", rc, out, "advanced the baseline")
        if s.git(s.main, "rev-parse", "refs/heads/dev") != dev_before:
            problems.append("a real run that advanced the lock moved dev")
        rc, out = s.merge_to_dev(s.main, "chore/tab", "--check-only")
        problems += _passed("check-only run, lock advanced", rc, out)
        return problems


def check_ack_open_blockers_reaches_devs_copy() -> list[str]:
    """On phase-9/x with an open `Blocks: phase-9` ticket, the named form
    refuses without --ack-open-blockers and passes with it, so the flag
    reaches dev's copy as well as the branch's."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        s.write(s.main, ".scratch/carry-forward/issues/1-t.md", "Status: open\nBlocks: phase-9\n\n# t\n")
        s.commit(s.main, "ticket")
        wt = s.branch("phase-9/x")
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.write(wt, "docs/reviews/phase-9-x.md", _EMPTY_REVIEW)
        s.commit(wt, "work")
        rc, out = s.merge_to_dev(s.main, "phase-9/x", "--check-only")
        problems = _refused("named form without --ack-open-blockers", rc, out, "Blocks: phase-9")
        rc, out = s.merge_to_dev(s.main, "phase-9/x", "--check-only", "--ack-open-blockers")
        return problems + _passed("named form with --ack-open-blockers", rc, out)


def check_merge_ready_runs_devs_copy() -> list[str]:
    """`pnpm merge-ready` runs the branch's copy of check_merge_ready.py and
    then dev's, so it refuses whenever dev's copy refuses. The branch widens
    its copy of the gate and has no review file: merge-ready must refuse,
    with or without `--branch`. `--review` reaches dev's copy: a review file
    at another path passes both copies. With its own review file the branch
    passes, and the output shows that dev's copy ran."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/widen")
        s.widen_the_gate(wt)
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "widen")
        rc, out = s.own_copy_only(wt)
        if rc != 0 or "review not required" not in out:
            return [f"test setup: the branch's own copy should exempt it: {out[-300:]!r}"]
        problems = []
        for argv in ((), ("--branch", "chore/widen")):
            rc, out = s.merge_ready(wt, *argv)
            problems += _refused(f"merge-ready {' '.join(argv)}".strip(), rc, out, "missing review")
        s.write(wt, "docs/reviews/elsewhere.md", _EMPTY_REVIEW)
        s.commit(wt, "review at another path")
        rc, out = s.merge_ready(wt, "--review", "docs/reviews/elsewhere.md")
        problems += _passed("merge-ready --review at another path", rc, out)
        s.write(wt, "docs/reviews/chore-widen.md", _EMPTY_REVIEW)
        s.commit(wt, "review")
        rc, out = s.merge_ready(wt)
        problems += _passed("merge-ready with its review file", rc, out)
        if rc == 0 and "by dev's copy" not in out:
            problems.append(f"merge-ready passed without saying it ran dev's copy: {out[-300:]!r}")
        return problems


def check_merge_ready_passes_ack_open_blockers_to_devs_copy() -> list[str]:
    """On phase-9/x with an open `Blocks: phase-9` ticket, `pnpm merge-ready`
    refuses without --ack-open-blockers and passes with it, so the flag
    reaches dev's copy as well as the branch's."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        s.write(s.main, ".scratch/carry-forward/issues/1-t.md", "Status: open\nBlocks: phase-9\n\n# t\n")
        s.commit(s.main, "ticket")
        wt = s.branch("phase-9/x")
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.write(wt, "docs/reviews/phase-9-x.md", _EMPTY_REVIEW)
        s.commit(wt, "work")
        rc, out = s.merge_ready(wt)
        problems = _refused("merge-ready without --ack-open-blockers", rc, out, "Blocks: phase-9")
        rc, out = s.merge_ready(wt, "--ack-open-blockers")
        problems += _passed("merge-ready with --ack-open-blockers", rc, out)
        if rc == 0 and "by dev's copy" not in out:
            problems.append(f"merge-ready passed without saying it ran dev's copy: {out[-300:]!r}")
        return problems


def check_editing_only_the_gate_cannot_skip_devs_copy() -> list[str]:
    """A branch that widens its copy of check_merge_ready.py and also defines
    a `merge_ready_at` that passes in that file must still be refused by the
    no-branch form: merge_to_dev.py takes `merge_ready_at` from
    scripts/gate_copy.py, which the branch did not edit."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/widen")
        s.widen_the_gate(wt)
        gate = wt / "scripts" / "check_merge_ready.py"
        stub = "\n\ndef merge_ready_at(*args, **kwargs):\n    return 0\n"
        s.write(wt, "scripts/check_merge_ready.py", gate.read_text(encoding="utf-8") + stub)
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "widen and stub")
        rc, out = s.merge_to_dev(wt, "--check-only")
        return _refused("no-branch form, only check_merge_ready.py edited", rc, out, "missing review")


def check_merge_ready_needs_both_copies_to_pass() -> list[str]:
    """`pnpm merge-ready` refuses `dev` itself; with `--branch` it checks the
    named branch with both copies; it refuses when the checkout's copy
    refuses even if dev's copy would pass; and it refuses when there is no
    local `dev` to read dev's copy from."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        rc, out = s.merge_ready(s.main)
        problems = _refused("merge-ready on dev", rc, out, "refuse to check 'dev'")
        other = s.branch("chore/other")
        s.write(other, "packages/x.ts", "export const x = 3;\n")
        s.commit(other, "product, no review")
        narrow = s.branch("chore/narrow")
        s.write(narrow, "packages/x.ts", "export const x = 4;\n")
        s.commit(narrow, "product, no review")
        wt = s.branch("chore/widen")
        s.widen_the_gate(wt)
        s.write(wt, "docs/reviews/chore-widen.md", _EMPTY_REVIEW)
        s.commit(wt, "widen, with its review")
        rc, out = s.merge_ready(wt, "--branch", "chore/other")
        problems += _refused("merge-ready --branch from a widened checkout", rc, out, "missing review")
        s.widen_the_gate(s.main)
        s.commit(s.main, "dev widens its gate")
        rc, out = s.own_copy_only(narrow)
        if rc == 0:
            return problems + [f"test setup: chore/narrow's own copy should refuse: {out[-300:]!r}"]
        rc, out = s.merge_ready(narrow)
        problems += _refused("merge-ready when only dev's copy passes", rc, out, "missing review")
        s.git(s.main, "branch", "-m", "dev", "dev-old")
        rc, out = s.own_copy_only(wt)
        if rc != 0:
            return problems + [f"test setup: with no dev, chore/widen's own copy should pass: {out[-300:]!r}"]
        rc, out = s.merge_ready(wt)
        problems += _refused("merge-ready with no local dev", rc, out, "cannot read")
        return problems


def check_a_tag_named_dev_does_not_move_the_merge_base() -> list[str]:
    """A tag named `dev` at the branch's product commit would make
    `git merge-base dev <branch>` start after it, leaving only a tooling
    commit to judge. Both forms must still see the product file."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/tag")
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "product")
        s.git(wt, "tag", "dev")
        s.write(wt, "docs/agents/foo.md", "tooling\n")
        s.commit(wt, "tooling")
        problems = []
        for label, cwd, argv in (("named form", s.main, ("chore/tag",)), ("no-branch form", wt, ())):
            rc, out = s.merge_to_dev(cwd, *argv, "--check-only")
            problems += _refused(f"{label} with a tag named dev", rc, out, "missing review")
        return problems


def _tag_dev_at_a_wider_gate(s: _Scratch) -> None:
    """Commit a widened gate on dev, tag that commit `dev`, then put dev's
    real gate back in a newer commit. git resolves a bare `dev` to the tag
    before the branch, so code that loads `dev:<file>` gets the wide gate."""
    gate = s.main / "scripts" / "check_merge_ready.py"
    strict = gate.read_text(encoding="utf-8")
    s.widen_the_gate(s.main)
    s.commit(s.main, "old, wider gate")
    s.git(s.main, "tag", "dev")
    s.write(s.main, "scripts/check_merge_ready.py", strict)
    s.commit(s.main, "dev's gate now")


def check_a_tag_named_dev_does_not_pick_devs_gate_copy() -> list[str]:
    """Review finding R2-1: with a tag `dev` at an old commit whose gate was
    wider, the no-branch form must still load dev's copy from the branch
    `dev`. The branch widens its own copy too, so only dev's copy refuses."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        _tag_dev_at_a_wider_gate(s)
        wt = s.branch("chore/tagwiden", "refs/heads/dev")
        s.widen_the_gate(wt)
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "widen")
        rc, out = s.merge_to_dev(wt, "--check-only")
        return _refused("no-branch form with a tag named dev at a wider gate", rc, out, "missing review")


def check_a_tag_named_dev_does_not_change_what_is_merged() -> list[str]:
    """Review finding R2-2: a real named run with a tag `dev` at an old
    commit and the branch `dev` ahead must merge the branch `dev` into the
    branch, so the gates check, and dev receives, a tree with dev's newer
    commits."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        s.git(s.main, "tag", "dev")
        wt = s.branch("chore/tagmerge", "refs/heads/dev")
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.write(wt, "docs/reviews/chore-tagmerge.md", _EMPTY_REVIEW)
        s.commit(wt, "work")
        s.write(s.main, "packages/y.ts", "export const y = 1;\n")
        s.commit(s.main, "dev moves on")
        dev_before = s.git(s.main, "rev-parse", "refs/heads/dev")
        rc, out = s.merge_to_dev(s.main, "chore/tagmerge")
        problems = _passed("real named run with a tag named dev", rc, out)
        merged = subprocess.run(
            ["git", "merge-base", "--is-ancestor", dev_before, "refs/heads/chore/tagmerge"],
            cwd=s.main, env=_scratch_env(),
        )
        if merged.returncode != 0:
            problems.append("the branch did not get the branch dev's tip merged in")
        tree = s.git(s.main, "rev-parse", "refs/heads/dev^{tree}")
        if tree != s.git(s.main, "rev-parse", "refs/heads/chore/tagmerge^{tree}"):
            problems.append("after a real named run, dev's tree is not the branch's")
        return problems


def check_an_ignored_review_file_does_not_count() -> list[str]:
    """A review file that an ignore rule hides from git is on disk but would
    not be merged, so a real named run must refuse and leave dev alone."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        wt = s.branch("chore/ignored")
        s.write(wt, "packages/x.ts", "export const x = 2;\n")
        s.commit(wt, "product")
        exclude = Path(s.git(s.main, "rev-parse", "--git-common-dir"))
        exclude = (exclude if exclude.is_absolute() else s.main / exclude) / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text("docs/reviews/\n", encoding="utf-8")
        s.write(wt, "docs/reviews/chore-ignored.md", _EMPTY_REVIEW)
        dev_before = s.git(s.main, "rev-parse", "refs/heads/dev")
        rc, out = s.merge_to_dev(s.main, "chore/ignored")
        problems = _refused("real named run with an ignored review file", rc, out, "ignored by git")
        if s.git(s.main, "rev-parse", "refs/heads/dev") != dev_before:
            problems.append("a refused real named run moved dev")
        return problems


def check_no_branch_run_on_dev_names_the_branch_form() -> list[str]:
    """The main folder stays on dev (docs/workflow.md § The loop, step 1),
    so a run with no branch from a folder on dev must point at the named
    form, not tell the folder to check out a branch."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        rc, out = s.merge_to_dev(s.main)
        problems = _refused("no-branch run in a folder on dev", rc, out, "pnpm merge-to-dev <branch>")
        if "check out" in out:
            problems.append(f"no-branch run on dev tells the folder to check out a branch: {out[-300:]!r}")
        return problems


def check_no_branch_conflict_does_not_send_the_folder_back() -> list[str]:
    """A no-branch run ends with `git checkout dev`; when its merge then
    conflicts, the advice must not be to check the branch out again in that
    folder (docs/workflow.md § The loop, step 1)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _Scratch(Path(tmp))
        dev_wt = s.tmp / "dev-wt"
        s.git(s.main, "switch", "-q", "-c", "feat/c")
        s.write(s.main, "packages/x.ts", "export const x = 2;\n")
        s.write(s.main, "docs/reviews/feat-c.md", _EMPTY_REVIEW)
        s.commit(s.main, "branch side")
        s.git(s.main, "worktree", "add", "-q", str(dev_wt), "dev")
        s.write(dev_wt, "packages/x.ts", "export const x = 3;\n")
        s.commit(dev_wt, "dev side")
        s.git(s.main, "worktree", "remove", str(dev_wt))
        rc, out = s.merge_to_dev(s.main)
        problems = _refused("no-branch run whose merge conflicts", rc, out, "git merge --abort")
        if "git checkout feat/c" in out:
            problems.append(f"after a conflict, the advice checks feat/c out again: {out[-300:]!r}")
        return problems


_LOCK = "data/wowsims-fork.lock.json"
_FORK_PIN_REFUSAL = "pins a new fork commit"


def _lock_text(commit: str, pushed: bool, comment: str) -> str:
    return json.dumps({"commit": commit, "pushed": pushed, "_comment": comment}, indent=2) + "\n"


def _fork_pin_scratch(tmp: Path) -> _Scratch:
    """A scratch repo whose dev has a fork lock and ignores vendor/."""
    s = _Scratch(tmp)
    s.write(s.main, ".gitignore", "__pycache__/\nvendor/\n")
    s.write(s.main, _LOCK, _lock_text("a" * 40, False, "pin a"))
    s.commit(s.main, "lock")
    return s


def _add_fork(s: _Scratch, wt: Path) -> None:
    """A clean git repo at `wt`/vendor/tbc-new-fork, as a pair has."""
    fork = wt / "vendor" / "tbc-new-fork"
    fork.mkdir(parents=True)
    s.git(fork, "init", "-q")
    s.git(
        fork, "-c", f"core.hooksPath={(s.tmp / 'no-hooks').as_posix()}", "-c", "user.name=t",
        "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "f",
    )


def check_fork_pin_refusal_skips_a_branch_with_no_fork_and_no_lock_edit() -> list[str]:
    """Ticket 833: dev re-pins the fork, but the branch's worktree has no
    fork and the branch never touched the lock, so neither reason in
    docs/agents/paired-worktrees.md applies and a real named run merges."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _fork_pin_scratch(Path(tmp))
        wt = s.branch("chore/nofork")
        s.write(wt, "docs/agents/foo.md", "tooling\n")
        s.commit(wt, "tooling")
        s.write(s.main, _LOCK, _lock_text("b" * 40, False, "pin b"))
        s.commit(s.main, "dev re-pins")
        rc, out = s.merge_to_dev(s.main, "chore/nofork")
        problems = _passed("real named run, no fork, no lock edit, dev re-pinned", rc, out)
        if _FORK_PIN_REFUSAL in out:
            problems.append(f"the fork-pin refusal fired with no fork and no lock edit: {out[-300:]!r}")
        return problems


def check_fork_pin_refusal_holds_for_a_worktree_with_a_fork() -> list[str]:
    """Ticket 833: the branch's worktree has a fork and dev pins a new fork
    commit, so the fork no longer matches dev's pin; a real named run
    refuses before it merges anything."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _fork_pin_scratch(Path(tmp))
        wt = s.branch("chore/fork")
        _add_fork(s, wt)
        s.write(wt, "docs/agents/foo.md", "tooling\n")
        s.commit(wt, "tooling")
        s.write(s.main, _LOCK, _lock_text("b" * 40, False, "pin b"))
        s.commit(s.main, "dev re-pins")
        branch_before = s.git(s.main, "rev-parse", "refs/heads/chore/fork")
        rc, out = s.merge_to_dev(s.main, "chore/fork")
        problems = _refused("real named run, fork, dev re-pinned", rc, out, _FORK_PIN_REFUSAL)
        if s.git(s.main, "rev-parse", "refs/heads/chore/fork") != branch_before:
            problems.append("a refused fork-pin run merged dev into the branch")
        return problems


def check_fork_pin_refusal_ignores_a_lock_change_that_keeps_the_commit() -> list[str]:
    """Ticket 833: dev changes only `pushed` and `_comment` (as 211e2755
    did), so the fork in the branch's worktree still matches dev's pin."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _fork_pin_scratch(Path(tmp))
        wt = s.branch("chore/pushed")
        _add_fork(s, wt)
        s.write(wt, "docs/agents/foo.md", "tooling\n")
        s.commit(wt, "tooling")
        s.write(s.main, _LOCK, _lock_text("a" * 40, True, "pin a, pushed"))
        s.commit(s.main, "dev marks the pin pushed")
        rc, out = s.merge_to_dev(s.main, "chore/pushed", "--check-only")
        # `--check-only` prints the refusal as a note that starts this way.
        if _FORK_PIN_REFUSAL in out or "a real run refuses" in out:
            return [f"the fork-pin refusal fired when only pushed and _comment changed: {out[-300:]!r}"]
        return []


def check_fork_pin_refusal_holds_for_a_branch_that_changed_the_lock() -> list[str]:
    """Ticket 833: the branch re-pinned and dev re-pinned too, so the lock's
    lines would conflict; a real named run refuses even with no fork."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _fork_pin_scratch(Path(tmp))
        wt = s.branch("chore/repin")
        s.write(wt, _LOCK, _lock_text("c" * 40, False, "pin c"))
        s.commit(wt, "branch re-pins")
        s.write(s.main, _LOCK, _lock_text("b" * 40, False, "pin b"))
        s.commit(s.main, "dev re-pins")
        rc, out = s.merge_to_dev(s.main, "chore/repin")
        return _refused("real named run, branch and dev re-pinned", rc, out, _FORK_PIN_REFUSAL)


def check_fork_pin_refusal_skips_a_lock_identical_to_devs() -> list[str]:
    """Review finding A4: the branch and dev wrote the same lock, so git
    merges it with no conflict and a branch with no fork merges."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        s = _fork_pin_scratch(Path(tmp))
        wt = s.branch("chore/samepin")
        s.write(wt, _LOCK, _lock_text("b" * 40, False, "pin b"))
        s.commit(wt, "branch re-pins")
        s.write(s.main, _LOCK, _lock_text("b" * 40, False, "pin b"))
        s.commit(s.main, "dev re-pins the same")
        s.write(wt, "docs/agents/foo.md", "tooling\n")
        s.commit(wt, "tooling")
        rc, out = s.merge_to_dev(s.main, "chore/samepin")
        problems = _passed("real named run, branch and dev wrote the same lock", rc, out)
        if _FORK_PIN_REFUSAL in out:
            problems.append(f"the fork-pin refusal fired for identical locks: {out[-300:]!r}")
        return problems


CHECKS = (
    check_fork_pin_refusal_skips_a_lock_identical_to_devs,
    check_fork_pin_refusal_skips_a_branch_with_no_fork_and_no_lock_edit,
    check_fork_pin_refusal_holds_for_a_worktree_with_a_fork,
    check_fork_pin_refusal_ignores_a_lock_change_that_keeps_the_commit,
    check_fork_pin_refusal_holds_for_a_branch_that_changed_the_lock,
    check_branch_cannot_exempt_itself_by_editing_the_gate,
    check_real_named_run_runs_devs_copy_after_merging_dev,
    check_ack_open_blockers_reaches_devs_copy,
    check_merge_ready_runs_devs_copy,
    check_merge_ready_passes_ack_open_blockers_to_devs_copy,
    check_editing_only_the_gate_cannot_skip_devs_copy,
    check_merge_ready_needs_both_copies_to_pass,
    check_a_tag_named_dev_does_not_move_the_merge_base,
    check_a_tag_named_dev_does_not_pick_devs_gate_copy,
    check_a_tag_named_dev_does_not_change_what_is_merged,
    check_an_ignored_review_file_does_not_count,
    check_no_branch_run_on_dev_names_the_branch_form,
    check_no_branch_conflict_does_not_send_the_folder_back,
    check_named_merge_runs_only_on_dev,
    check_gate_run_keeps_every_flag,
    check_layout_advance_asks_for_a_commit_and_runs_no_git,
    check_layout_advance_stops_a_real_run_but_not_a_check,
    check_porcelain_reads_paths_and_rename_sources,
    check_unrelated_dirty_files_do_not_block,
    check_dirty_file_the_merge_touches_blocks,
    check_staged_change_blocks_anywhere,
    check_ignored_files_never_block,
    check_touched_paths_match_whatever_the_case,
    check_untracked_devices_are_not_work,
    check_device_test_reads_the_file_type,
    check_empty_sandbox_stubs_are_not_work,
    check_clean_tree_check_skips_stubs_in_a_real_repo,
)


def main() -> int:
    problems = [p for check in CHECKS for p in check()]
    if not problems:
        print(f"merge_to_dev.py checks ok ({len(CHECKS)} checks)")
        return 0
    for p in problems:
        print(f"  FAIL: {p}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

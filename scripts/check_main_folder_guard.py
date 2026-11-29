#!/usr/bin/env python3
"""Check that the git hooks keep the main folder on `dev`.

Every session working on `dev` shares the main folder, so a session that
switches it to a feature branch moves their commits onto that branch. The
hooks refuse a commit or a merge commit in the main folder unless it is on
`dev` (docs/workflow.md § The loop, step 1). Linked worktrees are never
refused.

Each check builds a throwaway repo whose `core.hooksPath` is this repo's
`.githooks`, with a stub `npx` on PATH so pre-commit's lint-staged call
does nothing, and runs a real `git commit` or `git merge` in it:

- the main folder on `dev` commits, and merges with TBC_ALLOW_DEV_MERGE=1
  as `pnpm merge-to-dev` does, also when a tag is named `dev`;
- the main folder on another branch, or on a detached HEAD, is refused a
  commit and a clean merge commit (git runs `pre-merge-commit` there, not
  `pre-commit`);
- during a rebase the branch being rebased counts, so rebasing `dev` in the
  main folder may commit and rebasing another branch may not;
- a linked worktree on any branch commits and merges;
- a checkout with no `node_modules` is refused a commit, naming
  `pnpm install --frozen-lockfile` (ticket 801: lint-staged otherwise fails
  with "prettier ENOENT", which names neither).

    python scripts/check_main_folder_guard.py

Exit 0 ok, 1 a check failed.
"""

from __future__ import annotations

import os
import stat
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".githooks"
REFUSAL = "main folder stays on dev"
INSTALL = "pnpm install --frozen-lockfile"


class Repo:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.main = tmp / "main"
        self.wt = tmp / "wt"
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        npx = bin_dir / "npx"
        npx.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        npx.chmod(npx.stat().st_mode | stat.S_IXUSR)
        self.env = dict(os.environ, PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
        self.main.mkdir()
        self.ok("init", "-q", "-b", "dev", cwd=self.main)
        self.ok("config", "core.hooksPath", HOOKS.as_posix(), cwd=self.main)
        self.write(self.main, "f", "base\n")
        self.ok("add", "f", cwd=self.main)
        self.ok("commit", "-q", "--no-verify", "-m", "base", cwd=self.main)
        self.ok("branch", "feat/x", cwd=self.main)
        self.ok("worktree", "add", "-q", "-b", "feat/wt", str(self.wt), cwd=self.main)
        # What `pnpm install` leaves behind; pre-commit refuses without it.
        for folder in (self.main, self.wt):
            (folder / "node_modules").mkdir()
            self.write(folder / "node_modules", ".modules.yaml", "")

    def git(self, *argv: str, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *argv],
            cwd=cwd, env=env or self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )

    def ok(self, *argv: str, cwd: Path) -> str:
        done = self.git(*argv, cwd=cwd)
        if done.returncode != 0:
            raise RuntimeError(f"setup `git {' '.join(argv)}` failed: {done.stderr.strip()}")
        return done.stdout

    @staticmethod
    def write(folder: Path, name: str, text: str) -> None:
        (folder / name).write_text(text, encoding="utf-8")

    def commit(self, folder: Path, name: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        self.write(folder, name, f"{name}\n")
        self.ok("add", name, cwd=folder)
        return self.git("commit", "-q", "-m", name, cwd=folder, env=env)

    def side_branch(self, name: str, start: str, edit: str | None = None) -> None:
        """A branch off `start` with one commit, made without hooks. The
        commit writes `edit` when given, else a file of its own."""
        self.ok("branch", name, start, cwd=self.main)
        side = self.tmp / f"side-{name}"
        self.ok("worktree", "add", "-q", str(side), name, cwd=self.main)
        self.write(side, edit or f"{name}.txt", f"{name}\n")
        self.ok("add", ".", cwd=side)
        self.ok("commit", "-q", "--no-verify", "-m", name, cwd=side)
        self.ok("worktree", "remove", str(side), cwd=self.main)


def expect_ok(label: str, done: subprocess.CompletedProcess) -> list[str]:
    if done.returncode == 0:
        return []
    return [f"{label}: want rc 0, got {done.returncode}; stderr={done.stderr.strip()[-400:]!r}"]


def expect_refused(label: str, done: subprocess.CompletedProcess) -> list[str]:
    if done.returncode != 0 and REFUSAL in done.stderr:
        return []
    return [f"{label}: want a refusal naming {REFUSAL!r}, got rc {done.returncode}; "
            f"stderr={done.stderr.strip()[-400:]!r}"]


def check_main_folder_on_dev_commits(r: Repo) -> list[str]:
    return expect_ok("commit in the main folder on dev", r.commit(r.main, "a"))


def check_main_folder_on_a_branch_is_refused(r: Repo) -> list[str]:
    r.ok("switch", "-q", "feat/x", cwd=r.main)
    return expect_refused("commit in the main folder on feat/x", r.commit(r.main, "a"))


def check_main_folder_detached_is_refused(r: Repo) -> list[str]:
    r.ok("switch", "-q", "--detach", "dev", cwd=r.main)
    return expect_refused("commit in the main folder on a detached HEAD", r.commit(r.main, "a"))


def check_worktree_on_a_branch_commits(r: Repo) -> list[str]:
    return expect_ok("commit in a linked worktree on feat/wt", r.commit(r.wt, "a"))


def check_worktree_detached_commits(r: Repo) -> list[str]:
    r.ok("switch", "-q", "--detach", "dev", cwd=r.wt)
    return expect_ok("commit in a linked worktree on a detached HEAD", r.commit(r.wt, "a"))


def check_merge_commit_in_main_folder_on_a_branch_is_refused(r: Repo) -> list[str]:
    r.side_branch("side", "dev")
    r.ok("switch", "-q", "feat/x", cwd=r.main)
    done = r.git("merge", "--no-ff", "-m", "m", "side", cwd=r.main)
    return expect_refused("clean merge commit in the main folder on feat/x", done)


def check_merge_commit_in_worktree_is_allowed(r: Repo) -> list[str]:
    r.side_branch("side", "dev")
    done = r.git("merge", "--no-ff", "-m", "m", "side", cwd=r.wt)
    return expect_ok("clean merge commit in a linked worktree on feat/wt", done)


def check_merge_into_dev_as_merge_to_dev_does(r: Repo) -> list[str]:
    r.side_branch("side", "dev")
    env = dict(r.env, TBC_ALLOW_DEV_MERGE="1")
    done = r.git("merge", "--no-ff", "-m", "Merge branch 'side' into dev", "side", cwd=r.main, env=env)
    return expect_ok("merge into dev in the main folder with TBC_ALLOW_DEV_MERGE=1", done)


def check_tag_named_dev_does_not_lock_the_main_folder(r: Repo) -> list[str]:
    """With a tag `dev`, `git symbolic-ref --short HEAD` prints `heads/dev`.
    The main folder on the branch dev must still commit and take
    merge-to-dev's merge, which check_merge_to_dev.py's
    check_a_tag_named_dev_does_not_change_what_is_merged requires."""
    r.ok("tag", "dev", cwd=r.main)
    problems = expect_ok("commit in the main folder on dev with a tag named dev", r.commit(r.main, "a"))
    r.ok("reset", "-q", "--hard", cwd=r.main)  # a refused commit leaves `a` staged
    r.side_branch("side", "refs/heads/dev")
    env = dict(r.env, TBC_ALLOW_DEV_MERGE="1")
    done = r.git("merge", "--no-ff", "-m", "Merge branch 'side' into dev", "side", cwd=r.main, env=env)
    return problems + expect_ok("merge into dev in the main folder with a tag named dev", done)


def _conflicted_rebase(r: Repo, branch: str) -> None:
    """Leave the main folder mid-rebase of `branch` onto a conflicting commit."""
    r.side_branch("onto", "dev", edit="f")
    r.ok("switch", "-q", branch, cwd=r.main)
    r.write(r.main, "f", f"{branch}\n")
    r.ok("commit", "-q", "--no-verify", "-am", branch, cwd=r.main)
    rebase = r.git("rebase", "onto", cwd=r.main)
    if rebase.returncode == 0:
        raise RuntimeError(f"setup: rebasing {branch} onto onto did not conflict")
    r.write(r.main, "f", "resolved\n")
    r.ok("add", "f", cwd=r.main)


def check_rebasing_dev_in_main_folder_commits(r: Repo) -> list[str]:
    _conflicted_rebase(r, "dev")
    return expect_ok("commit in the main folder mid-rebase of dev",
                     r.git("commit", "-q", "-m", "resolved", cwd=r.main))


def check_rebasing_a_branch_in_main_folder_is_refused(r: Repo) -> list[str]:
    _conflicted_rebase(r, "feat/x")
    return expect_refused("commit in the main folder mid-rebase of feat/x",
                          r.git("commit", "-q", "-m", "resolved", cwd=r.main))


def check_commit_without_node_modules_names_install(r: Repo) -> list[str]:
    (r.wt / "node_modules" / ".modules.yaml").unlink()
    done = r.commit(r.wt, "a")
    if done.returncode != 0 and INSTALL in done.stderr:
        return []
    return [f"commit in a worktree with no node_modules: want a refusal naming {INSTALL!r}, "
            f"got rc {done.returncode}; stderr={done.stderr.strip()[-400:]!r}"]


CHECKS: tuple[Callable[[Repo], list[str]], ...] = (
    check_main_folder_on_dev_commits,
    check_main_folder_on_a_branch_is_refused,
    check_main_folder_detached_is_refused,
    check_worktree_on_a_branch_commits,
    check_worktree_detached_commits,
    check_merge_commit_in_main_folder_on_a_branch_is_refused,
    check_merge_commit_in_worktree_is_allowed,
    check_merge_into_dev_as_merge_to_dev_does,
    check_tag_named_dev_does_not_lock_the_main_folder,
    check_rebasing_dev_in_main_folder_commits,
    check_rebasing_a_branch_in_main_folder_is_refused,
    check_commit_without_node_modules_names_install,
)


def main() -> int:
    # This runs inside `pnpm verify`, which pre-push runs; the throwaway
    # repos' git calls must not follow a GIT_DIR it inherited.
    for k in [k for k in os.environ if k.startswith("GIT_") and not k.startswith("GIT_CONFIG")]:
        del os.environ[k]
    problems: list[str] = []
    failed = 0
    for check in CHECKS:
        with tempfile.TemporaryDirectory() as td:
            try:
                found = check(Repo(Path(td)))
            except RuntimeError as e:
                found = [f"{check.__name__}: {e}"]
        problems += found
        failed += bool(found)
    if not problems:
        print(f"main-folder guard checks ok ({len(CHECKS)} checks)")
        return 0
    for p in problems:
        print(f"  FAIL: {p}")
    print(f"main-folder guard: {failed} of {len(CHECKS)} checks failed")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Checks for scripts/worktree_pair.py: no git, no writes outside
a temp dir.

Follows the check_lock_merge.py convention -- a standalone script of small
checks, not a pytest suite (this repo has no pytest infra). Most checks are
pure; the delete guard and the run-log copy run on real files in a temp dir,
because the guard's whole job is reading real links. The git and install
half of worktree_pair.py is tested by live pair/unpair runs, recorded in
docs/agents/paired-worktrees.md.

    python scripts/check_worktree_pair.py

Exit 0 ok, 1 a check failed.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import go_env  # noqa: E402
import worktree_pair as wp  # noqa: E402


def check_name_accepts_a_short_slug() -> list[str]:
    problems = []
    for name in ("tab-sort", "x", "fix-585", "a1"):
        if wp.name_problem(name) is not None:
            problems.append(f"name {name!r} must be accepted: {wp.name_problem(name)}")
    return problems


def check_name_refuses_paths_and_odd_characters() -> list[str]:
    """The name becomes a folder under the pair root, so a separator or `..`
    would place the pair somewhere else."""
    problems = []
    for name in ("", "../x", "a/b", "a\\b", "Tab", "-x", "x y", "x" * 24):
        if wp.name_problem(name) is None:
            problems.append(f"name {name!r} must be refused")
    return problems


def check_unpair_hint_is_the_plain_command() -> list[str]:
    """The sandbox lets `pnpm wt:unpair *` out only as the plain command
    text; `pnpm -C <folder> wt:unpair` or `cd <folder> && ...` stays inside
    and stops half-way on the read-only .git/worktrees. A subagent's folder
    is fixed for each call, so a hint that names one folder to run from
    pushes it into one of those forms. The script finds the main checkout
    itself, so the hint names only the folder it must not run from: the
    pair."""
    problems = []
    pair_dir = Path("/home/u/tbc-wt/probe")
    for force, want in ((False, "pnpm wt:unpair probe"), (True, "pnpm wt:unpair probe --force")):
        got = wp.unpair_hint(pair_dir, "probe", force=force)
        if not got.startswith(f"`{want}`"):
            problems.append(f"unpair_hint must start with `{want}`, got {got!r}")
        if "-C" in got or "cd " in got:
            problems.append(f"unpair_hint must not change folder in the command, got {got!r}")
        if "any checkout" not in got or pair_dir.as_posix() not in got:
            problems.append(f"unpair_hint must say any checkout but the pair will do, got {got!r}")
    return problems


def check_target_length_budget() -> list[str]:
    """The deepest file a pair holds sits 196 characters below its root
    (measured 2026-10-10 with the command in the comment above
    worktree_pair.PATH_LIMIT), and
    git cannot delete past Windows' 260-character limit. With the margin, a
    root of 55 characters fits and 56 does not. The default root
    C:\\Users\\dgree\\Code\\lulz\\tbc-wt\\ is 32 characters, which leaves 23
    for the name: the name limit."""
    problems = []
    fits = "C:\\" + "a" * 52
    too_long = "C:\\" + "a" * 53
    if wp.length_problem(fits) is not None:
        problems.append(f"a {len(fits)}-character root must fit")
    if wp.length_problem(too_long) is None:
        problems.append(f"a {len(too_long)}-character root must be refused")
    return problems


# Modeled on `git worktree list --porcelain` (git 2.42, Windows): one block
# per worktree, blank-line separated, forward-slash paths. The third block's
# HEAD and pid are made up.
PORCELAIN = """worktree C:/Users/dgree/Code/lulz/tbc-gear-prio
HEAD 35aa31df85299aa9018f1272feda22024a799789
branch refs/heads/dev

worktree C:/Users/dgree/Code/lulz/tbc-wt/tab-sort
HEAD 316326a95928bb441a94db1c21d1501b3b0c0726
detached

worktree C:/Users/dgree/Code/lulz/tbc-wt/other
HEAD 0b358d45aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
branch refs/heads/feat/sort
locked claude agent agent-a1 (pid 1)
"""


def check_branch_holder_names_the_worktree() -> list[str]:
    entries = wp.parse_worktrees(PORCELAIN)
    problems = []
    if wp.branch_holder("dev", entries) != "C:/Users/dgree/Code/lulz/tbc-gear-prio":
        problems.append("dev is held by the main checkout")
    if wp.branch_holder("feat/sort", entries) != "C:/Users/dgree/Code/lulz/tbc-wt/other":
        problems.append("feat/sort is held by tbc-wt/other (a locked block)")
    return problems


def check_branch_holder_is_none_for_a_free_branch() -> list[str]:
    """A detached worktree holds no branch, and a branch name must match whole:
    `sort` is not `feat/sort`."""
    entries = wp.parse_worktrees(PORCELAIN)
    problems = []
    for branch in ("sort", "feat/upgrades-tab-react", "de"):
        if wp.branch_holder(branch, entries) is not None:
            problems.append(f"{branch!r} is held by no worktree")
    return problems


def check_is_locked_reads_the_locked_line() -> list[str]:
    """Claude Code locks the worktrees it runs agents in; unpair checks this
    before removing either half, so a lock never leaves a half-removed pair."""
    entries = wp.parse_worktrees(PORCELAIN)
    problems = []
    if not wp.is_locked("C:\\Users\\dgree\\Code\\lulz\\tbc-wt\\other", entries):
        problems.append("tbc-wt/other has a locked line")
    if wp.is_locked("C:/Users/dgree/Code/lulz/tbc-wt/tab-sort", entries):
        problems.append("tbc-wt/tab-sort is not locked")
    return problems


def check_is_listed_ignores_slash_and_case_spelling() -> list[str]:
    """git prints `C:/Users/...`; Python builds `C:\\Users\\...`. Both name one
    folder on Windows, so the confirmation after unpair must not miss it."""
    entries = wp.parse_worktrees(PORCELAIN)
    problems = []
    if not wp.is_listed("c:\\users\\dgree\\Code\\lulz\\tbc-wt\\tab-sort", entries):
        problems.append("a backslash, lower-case spelling must match")
    if wp.is_listed("C:/Users/dgree/Code/lulz/tbc-wt/tab", entries):
        problems.append("a prefix of a listed path is not listed")
    return problems


def check_links_outside_finds_only_escaping_links() -> list[str]:
    """pnpm fills node_modules with junctions that stay inside the pair; a
    junction into the main checkout's vendor/ (the 558 layout, ticket 572)
    escapes it, and deleting through it deletes the main checkout's files."""
    root = "C:\\Users\\dgree\\Code\\lulz\\tbc-wt\\tab-sort"
    links = [
        (root + "\\node_modules\\react", "\\\\?\\" + root + "\\node_modules\\.pnpm\\react"),
        (root + "\\apps\\web\\node_modules\\core", "c:/users/dgree/code/lulz/tbc-wt/tab-sort/packages/core"),
        (root + "\\vendor\\atlasloot", "C:\\Users\\dgree\\Code\\lulz\\tbc-gear-prio\\vendor\\atlasloot"),
        (root + "\\vendor\\x", "C:\\Users\\dgree\\Code\\lulz\\tbc-wt\\tab-sort-2\\x"),
    ]
    got = [link for link, _ in wp.links_outside(root, links)]
    want = [root + "\\vendor\\atlasloot", root + "\\vendor\\x"]
    if got != want:
        return [f"links_outside gave {got}, want {want}"]
    return []


def check_long_path_prefixes_once() -> list[str]:
    problems = []
    got = wp.long_path("C:\\a\\b")
    if got != "\\\\?\\C:\\a\\b":
        problems.append(f"a plain absolute path gets the prefix, got {got!r}")
    if wp.long_path("\\\\?\\C:\\a") != "\\\\?\\C:\\a":
        problems.append("an already-prefixed path keeps one prefix")
    if wp.long_path("C:/a/b") != "\\\\?\\C:\\a\\b":
        problems.append("the prefix needs backslashes: forward slashes are not normalised under it")
    return problems


def check_node_version_floor() -> list[str]:
    """`pnpm install` refuses below 22.5 (engine-strict), and tool shells here
    often start on Node 20 (known-traps.md), so pair checks before it makes
    anything."""
    problems = []
    for text, ok in (
        ("v22.17.1\n", True),
        ("v22.5.0", True),
        ("v23.0.0", True),
        ("v22.4.9", False),
        ("v20.18.1", False),
        ("", False),
        ("garbage", False),
    ):
        if wp.node_ok(text) != ok:
            problems.append(f"node_ok({text!r}) must be {ok}")
    return problems


def check_main_checkout_comes_from_the_common_dir() -> list[str]:
    """Run from a pair, `--git-common-dir` still names the main checkout's
    `.git`, so the main checkout is its parent. Anything else (a bare repo, a
    separate git dir) is refused rather than guessed."""
    problems = []
    got = wp.main_from_common_dir("C:/Users/dgree/Code/lulz/tbc-gear-prio/.git")
    if got is None or not wp.same_path(got, "C:\\Users\\dgree\\Code\\lulz\\tbc-gear-prio"):
        problems.append(f"the parent of .git is the main checkout, got {got!r}")
    for odd in ("C:/repos/tbc.git", "C:/x/.git/worktrees/tab-sort", ""):
        if wp.main_from_common_dir(odd) is not None:
            problems.append(f"{odd!r} must be refused")
    return problems


def check_vendor_inputs_follow_the_engine_lock_tag() -> list[str]:
    """The binary folder is named from the lock's tag, as cli-wiring.ts
    resolveWowsimcli builds it."""
    got = wp.vendor_inputs("5262ff38", "win32-x64")
    want = ["atlasloot", "wowsims", "wowsimcli-5262ff38-win32-x64"]
    if got != want:
        return [f"vendor_inputs gave {got}, want {want}"]
    return []


def check_ignored_build_output_is_not_work() -> list[str]:
    """`git status --porcelain --ignored` in a fresh pair (2026-10-10) lists
    only installs and generated files; unpair may delete those freely."""
    lines = """!! apps/web/dist-server/
!! apps/web/node_modules/
!! apps/web/tsconfig.tsbuildinfo
!! node_modules/
!! packages/core/dist/
!! scripts/__pycache__/
!! vendor/
!! sim/core/proto/api.pb.go
!! ui/generated/proto/api.ts
!! ui/generated/proto/google/
!! ui/sim/wasm/bulk_sim/constants_auto_gen.ts
!! dist/
!! binary_dist/
!! .stylelintcache
!! sim/rogue/TestRogue.results.tmp
!! coverage/
!! .claude/settings.local.json
!! .scratch/agent-runs/
!! wowsimtbc.exe
"""
    got = wp.unexpected_ignored(lines)
    if got:
        return [f"build output must not count as work, got {got}"]
    return []


def check_scratch_counts_as_work_whatever_its_folder_names() -> list[str]:
    """A stage folder named `dist` or `vendor` is still a stage record: a
    build-output name only counts where installs and builds put it. The run
    log is the exception, because unpair copies it to the main checkout."""
    lines = """!! .scratch/dist/
!! .scratch/stage-gate/vendor/
!! .scratch/agent-runs/
!! docs/node_modules/
"""
    got = wp.unexpected_ignored(lines)
    want = [".scratch/dist/", ".scratch/stage-gate/vendor/", "docs/node_modules/"]
    if got != want:
        return [f"unexpected_ignored gave {got}, want {want}"]
    return []


def check_ignored_work_is_reported() -> list[str]:
    """`.scratch/` is ignored, and a session keeps stage records there; an
    unpair that deletes it unasked loses them."""
    lines = """!! node_modules/
!! .scratch/stage-gate/x/
!! .env
!! ui/features/upgrades/adapters/local.wcl-credentials.ts
!! wowsimtbc-notes.md
!! wowsimcli-scratch/
"""
    got = wp.unexpected_ignored(lines)
    want = [
        ".scratch/stage-gate/x/",
        ".env",
        "ui/features/upgrades/adapters/local.wcl-credentials.ts",
        # The fork ignores /wowsimtbc* and /wowsimcli*; only the built
        # binaries themselves are safe to delete.
        "wowsimtbc-notes.md",
        "wowsimcli-scratch/",
    ]
    if got != want:
        return [f"unexpected_ignored gave {got}, want {want}"]
    return []


def check_leftover_is_deleted_only_once_git_let_go() -> list[str]:
    """git refuses a locked worktree, or one that gained files, before it
    deletes anything, and keeps the registration. Deleting the folder then
    would override that refusal. A leftover that git has unregistered is what
    the fallback exists for."""
    problems = []
    cases = (
        # (still registered after git's attempt, folder exists) -> action
        ((False, False), "done"),
        ((False, True), "delete"),
        ((True, True), "refuse"),
        ((True, False), "done"),
    )
    for args, want in cases:
        got = wp.leftover_action(*args)
        if got != want:
            problems.append(f"leftover_action{args} gave {got!r}, want {want!r}")
    return problems


def check_unregistered_folder_is_deleted_only_with_force_or_a_mark() -> list[str]:
    """A folder at a pair path that git does not register holds work no check
    can see, so unpair refuses it. An earlier unpair that ran its checks and
    then failed half-way leaves a mark, and that mark lets a plain rerun
    finish the job (2026-10-10: a locked tsc.exe stopped the fork's delete
    after git had dropped its registration)."""
    problems = []
    # A folder with its own .git folder is a separate clone, never a worktree
    # leftover, so a mark does not cover it (review A1).
    cases = (
        # (force, started, own_repo) -> refused
        ((False, False, False), True),
        ((True, False, False), False),
        ((False, True, False), False),
        ((False, True, True), True),
        ((True, True, True), False),
    )
    for args, refused in cases:
        got = wp.unregistered_problem("C:\\p\\vendor\\tbc-new-fork", "C:\\fork", *args)
        if (got is not None) != refused:
            problems.append(f"unregistered_problem(force, started, own_repo={args}) gave {got!r}")
    return problems


def check_failed_unpair_keeps_its_mark_only_for_an_unregistered_half() -> list[str]:
    """A run that git refused before deleting anything leaves both halves
    registered, and its mark must go: a mark left behind would let a later
    plain rerun delete an unregistered folder there unchecked (review A1). A
    run that left a half git no longer registers keeps it, so the rerun can
    finish."""
    problems = []
    cases = (
        # [(exists, registered) for main, fork] -> keep
        ([(True, True), (True, True)], False),
        ([(True, True), (False, False)], False),
        ([(True, True), (True, False)], True),
        ([(True, False), (False, False)], True),
        ([(False, False), (False, False)], False),
    )
    for halves, keep in cases:
        if wp.mark_still_needed(halves) != keep:
            problems.append(f"mark_still_needed({halves}) must be {keep}")
    return problems


def check_unpair_mark_round_trip() -> list[str]:
    """The mark sits in the main checkout's .git, which removing the pair never
    touches, and it is per name. Temp dir only."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        main = Path(td, "main")
        (main / ".git").mkdir(parents=True)
        if wp.unpair_started(main, "probe"):
            problems.append("no mark before mark_unpair_started")
        wp.mark_unpair_started(main, "probe", Path(td, "tbc-wt", "probe"), force=True)
        if not wp.unpair_started(main, "probe"):
            problems.append("the mark must be found after mark_unpair_started")
        text = wp.unpair_mark(main, "probe").read_text(encoding="utf-8")
        if "skips the work checks" not in text or "passed" in text:
            problems.append(f"a --force mark must not claim the work checks passed (review P5), got {text!r}")
        if wp.unpair_started(main, "probe-2"):
            problems.append("a mark for probe must not count for probe-2")
        if not wp.is_inside(str(wp.unpair_mark(main, "probe")), str(main / ".git")):
            problems.append(f"the mark must sit in .git, got {wp.unpair_mark(main, 'probe')}")
        wp.clear_unpair_mark(main, "probe")
        wp.clear_unpair_mark(main, "probe")
        if wp.unpair_started(main, "probe"):
            problems.append("clear_unpair_mark must remove the mark, and a second clear must not fail")
    return problems


def check_processes_using_the_pair_are_found() -> list[str]:
    """A program inside the pair (tsc.exe under node_modules, the backend) or a
    command line naming the pair can hold files there open, and Windows then
    refuses the delete half-way. The unpair run itself and the shells that
    started it are not counted. Rows are modeled on Get-CimInstance
    Win32_Process; the pids are made up."""
    root = "C:\\Users\\dgree\\Code\\lulz\\tbc-wt\\probe"
    procs = [
        {"ProcessId": 10, "ParentProcessId": 1, "Name": "tsc.exe",
         "ExecutablePath": root + "\\vendor\\tbc-new-fork\\node_modules\\.bin\\tsc.exe", "CommandLine": "tsc -w"},
        {"ProcessId": 11, "ParentProcessId": 1, "Name": "node.exe",
         "ExecutablePath": "C:\\node\\node.exe", "CommandLine": "node c:/users/dgree/code/lulz/tbc-wt/probe/x.js"},
        {"ProcessId": 12, "ParentProcessId": 1, "Name": "powershell.exe",
         "ExecutablePath": "C:\\ps\\powershell.exe", "CommandLine": f'powershell -c "cd \'{root}\'"'},
        {"ProcessId": 13, "ParentProcessId": 1, "Name": "node.exe",
         "ExecutablePath": "C:\\node\\node.exe", "CommandLine": "node C:\\Users\\dgree\\Code\\lulz\\tbc-wt\\probe-2\\x.js"},
        {"ProcessId": 14, "ParentProcessId": 1, "Name": "System", "ExecutablePath": None, "CommandLine": None},
        {"ProcessId": 20, "ParentProcessId": 21, "Name": "python.exe",
         "ExecutablePath": "C:\\py\\python.exe", "CommandLine": f"python worktree_pair.py unpair probe {root}"},
        {"ProcessId": 21, "ParentProcessId": 22, "Name": "bash.exe", "Created": 100,
         "ExecutablePath": "C:\\git\\bash.exe", "CommandLine": f"bash -c 'ls {root}; pnpm wt:unpair probe'"},
        # Claude Code's Bash tool spells paths the Git Bash way (review A3).
        {"ProcessId": 15, "ParentProcessId": 1, "Name": "bash.exe",
         "ExecutablePath": "C:\\git\\bash.exe", "CommandLine": 'bash -c "cd /c/Users/dgree/Code/lulz/tbc-wt/probe && pnpm dev"'},
        {"ProcessId": 16, "ParentProcessId": 1, "Name": "node.exe",
         "ExecutablePath": "C:\\node\\node.exe", "CommandLine": "node C:\\\\Users\\\\dgree\\\\Code\\\\lulz\\\\tbc-wt\\\\probe\\\\x.js"},
        # A /c/ inside a longer path is not a drive.
        {"ProcessId": 17, "ParentProcessId": 1, "Name": "x.exe",
         "ExecutablePath": "C:\\x.exe", "CommandLine": "x C:/a/c/Users/dgree/Code/lulz/tbc-wt/probe"},
        # pid 22 exited and Windows reused its id for a holder made after
        # bash (pid 21), so it is not a starter of this run (review A4).
        {"ProcessId": 22, "ParentProcessId": 1, "Name": "tsc.exe", "Created": 200,
         "ExecutablePath": root + "\\node_modules\\tsc.exe", "CommandLine": "tsc -w"},
    ]
    procs[5]["Created"] = 150
    problems = []
    found = wp.processes_using(root, procs, 20)
    got = sorted(p["ProcessId"] for p in found)
    if got != [10, 11, 12, 15, 16, 22]:
        problems.append(f"processes_using gave pids {got}, want [10, 11, 12, 15, 16, 22]")
    shown = wp.describe_processes(found + [procs[4]])
    for want in ("pid 10 " + root + "\\vendor", "tsc -w", "pid 14 System"):
        if want not in shown:
            problems.append(f"describe_processes must show {want!r}, got {shown!r}")
    return problems


def check_locked_file_is_named_and_rerun_is_offered() -> list[str]:
    """Windows will not delete a file another handle has open without delete
    sharing, which is how Python opens files. delete_folder must name that
    file and tell the user that rerunning unpair finishes the job; once the
    handle is closed, it must delete the rest. Temp dir only; Windows only,
    because other systems delete open files."""
    if os.name != "nt":
        return []
    problems = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td, "probe")
        (root / "node_modules" / "bin").mkdir(parents=True)
        (root / "src").mkdir()
        locked = root / "node_modules" / "bin" / "tsc.exe"
        locked.write_text("x", encoding="utf-8")
        (root / "src" / "free.txt").write_text("x", encoding="utf-8")
        with open(locked, encoding="utf-8"):
            try:
                wp.delete_folder(root, "pnpm wt:unpair probe")
                problems.append("delete_folder must refuse while a file is held open")
            except wp.Refusal as exc:
                msg = str(exc)
                for want in (str(locked), "A process holds them open", "run `pnpm wt:unpair probe` again"):
                    if want not in msg:
                        problems.append(f"the refusal must contain {want!r}, got {msg!r}")
            if (root / "src").exists():
                problems.append("files nothing holds must still be deleted")
        wp.delete_folder(root, "probe")
        if root.exists():
            problems.append("delete_folder must finish once the handle is closed")
    return problems


def link_dir(link: str, target: str) -> None:
    """A junction on Windows (no admin right needed), a symlink elsewhere."""
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, check=True)
    else:
        os.symlink(target, link, target_is_directory=True)


def unlink_dir(link: str) -> None:
    """Remove the link itself; rmdir on a junction never touches its target."""
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "rmdir", link], capture_output=True)
    elif os.path.islink(link):
        os.unlink(link)


def check_delete_guard_on_real_links() -> list[str]:
    """find_links reads real links, one level deep and nested; links_outside
    keeps only the escaping one; delete_folder refuses that tree and leaves the
    linked folder's file alone, then deletes the tree once the escaping link
    is gone. Writes only to a temp dir."""
    problems: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        root = os.path.join(td, "pair")
        outside = os.path.join(td, "outside")
        os.makedirs(os.path.join(root, "a", "b"))
        os.makedirs(outside)
        keep = os.path.join(outside, "keep.txt")
        Path(keep).write_text("main checkout file", encoding="utf-8")
        out_link = os.path.join(root, "a", "b", "out")
        in_link = os.path.join(root, "in")
        try:
            link_dir(out_link, outside)
            link_dir(in_link, os.path.join(root, "a"))
            links = wp.find_links(Path(root))
            escaping = [wp.norm_path(link) for link, _ in wp.links_outside(root, links)]
            if len(links) != 2:
                problems.append(f"find_links found {len(links)} links, want 2: {links}")
            if escaping != [wp.norm_path(out_link)]:
                problems.append(f"escaping links {escaping}, want only {out_link}")
            try:
                wp.delete_folder(Path(root), "probe")
                problems.append("delete_folder must refuse a tree with a link out of it")
            except wp.Refusal:
                pass
            if not (os.path.isdir(root) and os.path.isfile(keep)):
                problems.append("a refused delete must leave the tree and the linked file")
            unlink_dir(out_link)
            wp.delete_folder(Path(root), "probe")
            if os.path.exists(root):
                problems.append("delete_folder must delete a tree whose links stay inside it")
            if not os.path.isfile(keep):
                problems.append("deleting the pair deleted a file outside it")
        except (OSError, subprocess.CalledProcessError, wp.Refusal) as exc:
            problems.append(f"delete guard check could not run: {exc!r}")
        finally:
            for link in (out_link, in_link):
                unlink_dir(link)
    return problems


def check_run_logs_are_kept_without_overwriting() -> list[str]:
    """unpair copies a pair's run logs into the main checkout before deleting
    the pair, and a name already there keeps its file. Temp dir only."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        pair, main = Path(td, "probe"), Path(td, "main")
        (pair / ".scratch" / "agent-runs").mkdir(parents=True)
        (main / ".scratch" / "agent-runs").mkdir(parents=True)
        (pair / ".scratch" / "agent-runs" / "s1.jsonl").write_text("pair s1", encoding="utf-8")
        (pair / ".scratch" / "agent-runs" / "s2.jsonl").write_text("pair s2", encoding="utf-8")
        (main / ".scratch" / "agent-runs" / "s1.jsonl").write_text("main s1", encoding="utf-8")
        (main / ".scratch" / "agent-runs" / "s1.pair-probe.jsonl").write_text(
            "earlier pair probe", encoding="utf-8"
        )
        (pair / ".scratch" / "agent-runs" / "sub").mkdir()
        (pair / ".scratch" / "agent-runs" / "sub" / "s3.jsonl").write_text("pair sub s3", encoding="utf-8")
        wp.keep_run_logs(pair, main)
        runs = main / ".scratch" / "agent-runs"
        want = {
            "s1.jsonl": "main s1",
            "s1.pair-probe.jsonl": "earlier pair probe",
            "s1.pair-probe-2.jsonl": "pair s1",
            "s2.jsonl": "pair s2",
            "sub/s3.jsonl": "pair sub s3",
        }

        def listing() -> dict[str, str]:
            return {
                p.relative_to(runs).as_posix(): p.read_text(encoding="utf-8")
                for p in runs.rglob("*")
                if p.is_file()
            }

        if listing() != want:
            problems.append(f"main run logs after keep_run_logs: {listing()}, want {want}")
        # A rerun after a refused unpair copies nothing twice.
        wp.keep_run_logs(pair, main)
        if listing() != want:
            problems.append(f"a second keep_run_logs changed the logs: {sorted(listing())}")
    return problems


def check_other_worktrees_inside_the_pair_are_found() -> list[str]:
    """A second fork worktree under the pair's vendor/ is found; a sibling
    pair whose name starts the same is not."""
    root = "C:/Users/dgree/Code/lulz/tbc-wt/tab-sort"
    entries = wp.parse_worktrees(
        f"""worktree {root}
HEAD 1

worktree {root}/vendor/tbc-new-fork
HEAD 2

worktree {root}/vendor/tbc-new-fork-b
HEAD 3
branch refs/heads/w/b

worktree C:/Users/dgree/Code/lulz/tbc-wt/tab-sort-2
HEAD 4
"""
    )
    got = wp.other_worktrees_inside(root, [root, root + "/vendor/tbc-new-fork"], entries)
    want = [root + "/vendor/tbc-new-fork-b"]
    if got != want:
        return [f"other_worktrees_inside gave {got}, want {want}"]
    return []


def check_unknown_vendor_folders_are_found() -> list[str]:
    """`git status --ignored` reports a pair's vendor/ as one line, so a folder
    someone added there (notes, a clone) is invisible to it."""
    names = ["atlasloot", "wowsims", "wowsimcli-5262ff38-win32-x64", "wowsimcli-v0.0.101-win32-x64",
             "tbc-new-fork", "my-notes", "tbc-new-fork-b"]
    got = wp.unknown_vendor_folders(names)
    if got != ["my-notes", "tbc-new-fork-b"]:
        return [f"unknown_vendor_folders gave {got}"]
    return []


def check_unsaved_work_on_a_real_repo() -> list[str]:
    """unsaved_work, the gate before every delete, on a real git repo in a
    temp dir: a folder added under the ignored vendor/ (A13) and an untracked
    file hidden by status.showUntrackedFiles=no (A14) both count as work."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td, "pair")
        repo.mkdir()

        def git(*args: str) -> None:
            subprocess.run(
                ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                capture_output=True,
                check=True,
            )

        git("init", "-q")
        (repo / ".gitignore").write_text("vendor/\n", encoding="utf-8")
        git("add", ".gitignore")
        git("commit", "-q", "-m", "init")
        (repo / "vendor" / "wowsims").mkdir(parents=True)
        if wp.unsaved_work(repo) is not None:
            problems.append(f"a clean pair with a known vendor/ folder has no work: {wp.unsaved_work(repo)}")
        (repo / "vendor" / "my-notes").mkdir()
        (repo / "vendor" / "my-notes" / "plan.md").write_text("notes", encoding="utf-8")
        found = wp.unsaved_work(repo) or ""
        if "vendor/my-notes/" not in found:
            problems.append(f"a folder added under vendor/ must count as work, got {found!r}")
        shutil.rmtree(repo / "vendor" / "my-notes")
        git("config", "status.showUntrackedFiles", "no")
        (repo / "work.txt").write_text("work", encoding="utf-8")
        found = wp.unsaved_work(repo) or ""
        if "work.txt" not in found:
            problems.append(f"showUntrackedFiles=no must not hide untracked work, got {found!r}")
    return problems


def check_disposable_names_match_whole_paths() -> list[str]:
    """A backup next to settings.local.json is the user's file, not Claude
    Code's."""
    got = wp.unexpected_ignored("!! .claude/settings.local.json.bak\n!! .claude/settings.local.json\n")
    if got != [".claude/settings.local.json.bak"]:
        return [f"unexpected_ignored gave {got}"]
    return []


def check_make_env_turns_vcs_stamping_off() -> list[str]:
    """`make dist/tbc/.dirstamp` builds lib.wasm with `go build`, which fails
    in a pair while Go stamps VCS data (ticket 856)."""

    def fake_run(args: list[str], **_kw: object):
        return types.SimpleNamespace(returncode=0, stdout="-mod=mod\n")

    real = go_env.subprocess
    go_env.subprocess = types.SimpleNamespace(run=fake_run, PIPE=subprocess.PIPE)
    try:
        flags = wp.make_env().get("GOFLAGS")
    finally:
        go_env.subprocess = real
    if flags != "-mod=mod -buildvcs=false":
        return [f"make_env gave GOFLAGS {flags!r}, want '-mod=mod -buildvcs=false'"]
    return []


def check_failing_go_env_refuses_without_a_traceback() -> list[str]:
    """`pair` calls make_env() before its own `try`, so only main()'s Refusal
    handler stands between a failing `go env` and a traceback."""

    def fake_run(args: list[str], **_kw: object):
        raise subprocess.CalledProcessError(1, args)

    real_run, real_pair = go_env.subprocess, wp.pair
    go_env.subprocess = types.SimpleNamespace(run=fake_run, PIPE=subprocess.PIPE)
    wp.pair = lambda _args: wp.make_env() and 0
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            rc = wp.main(["pair", "x", "x", "--fork-detached"])
    except subprocess.CalledProcessError as exc:
        return [f"a failing go env escaped main() as {exc!r}"]
    finally:
        go_env.subprocess, wp.pair = real_run, real_pair
    want = "[wt] refused: step failed (rc=1): go env GOFLAGS"
    if rc != 1 or err.getvalue().strip() != want:
        return [f"a failing go env gave rc={rc}, stderr {err.getvalue()!r}; want rc=1, {want!r}"]
    return []


def check_commit_runs_git_commit_in_a_registered_pair() -> list[str]:
    """`wt:commit` is the one way a sandboxed agent commits in a pair's main
    half, so it must reach exactly that worktree, pass git's arguments
    through untouched, return git's exit code, and refuse a bad name or a
    folder the main repo never registered (temp repo, real git)."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        main_dir = Path(td, "main")
        main_dir.mkdir()

        def git(repo: Path, *args: str) -> str:
            return subprocess.run(
                ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
            ).stdout.strip()

        git(main_dir, "init", "-q", "-b", "dev")
        for k, v in (("user.name", "t"), ("user.email", "t@t")):
            git(main_dir, "config", k, v)
        git(main_dir, "commit", "-q", "--allow-empty", "-m", "init")
        pair = Path(td, wp.PAIR_DIR, "p1")
        git(main_dir, "worktree", "add", "-q", "-b", "feat/p1", str(pair))
        (pair / "a.txt").write_text("a", encoding="utf-8")
        git(pair, "add", "a.txt")

        rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "two words"])
        if rc != 0:
            problems.append(f"commit in a registered pair gave rc={rc}")
        subject = git(pair, "log", "-1", "--format=%s")
        if subject != "two words":
            problems.append(f"the commit message must pass through as one argument, got {subject!r}")
        if git(main_dir, "log", "-1", "--format=%s", "dev") != "init":
            problems.append("the commit must land on the pair's branch, not the main checkout's")

        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "nothing staged"])
        if rc != 1:
            problems.append(f"a git commit with nothing to commit gave rc={rc}; want git's rc=1")

        for name in ("../main", "P1"):
            try:
                wp.commit_in_pair(main_dir, name, ["-m", "x"])
                problems.append(f"name {name!r} must be refused")
            except wp.Refusal:
                pass

        Path(td, wp.PAIR_DIR, "stray").mkdir()
        try:
            wp.commit_in_pair(main_dir, "stray", ["-m", "x"])
            problems.append("a folder the main repo has not registered must be refused")
        except wp.Refusal as exc:
            if "not a worktree" not in str(exc):
                problems.append(f"unregistered folder refusal should say so, got {exc}")
    return problems


def check_commit_adds_new_paths_after_double_dash() -> list[str]:
    """The sandbox cannot write the pair's index, so `git -C <pair> add`
    fails and a new file could not be committed at all. Paths after `--` are
    added first, and only those; a path outside the pair, directly or through
    a symlinked folder, must not reach the commit (temp repo, real git)."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)

        def git(*args: str) -> str:
            return subprocess.run(["git", "-C", str(pair), *args], capture_output=True, text=True).stdout.strip()

        (pair / "new.txt").write_text("new", encoding="utf-8")
        (pair / "other.txt").write_text("other", encoding="utf-8")
        rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "add new", "--", "new.txt"])
        if rc != 0:
            problems.append(f"committing a new file named after -- gave rc={rc}")
        if git("ls-tree", "--name-only", "HEAD") != "new.txt":
            problems.append(f"HEAD must hold new.txt and only it, got {git('ls-tree', '--name-only', 'HEAD')!r}")
        if git("status", "--porcelain") != "?? other.txt":
            problems.append(f"only the named path may be added, got status {git('status', '--porcelain')!r}")

        # The message is `--`; the second `--` starts the paths.
        rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "--", "--", "other.txt"])
        if rc != 0 or git("log", "-1", "--format=%s") != "--" or "other.txt" not in git("ls-tree", "--name-only", "HEAD"):
            problems.append(f"a message of -- must not be read as the path separator, got rc={rc}")

        (pair / ".gitignore").write_text("ign.txt\n", encoding="utf-8")
        (pair / "ign.txt").write_text("ignored", encoding="utf-8")
        rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "ignored", "--", "ign.txt"])
        if rc == 0 or "ign.txt" in git("ls-files", "--stage"):
            problems.append(f"an ignored file must not be added, got rc={rc}")

        secret_dir = Path(td, "hidden")
        secret_dir.mkdir()
        (secret_dir / "secret.txt").write_text("secret", encoding="utf-8")
        os.symlink(secret_dir, pair / "link", target_is_directory=True)
        head = git("rev-parse", "HEAD")
        for path in (str(secret_dir / "secret.txt"), "../../hidden/secret.txt", "link/secret.txt"):
            try:
                rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "leak", "--", path])
                if rc == 0:
                    problems.append(f"a path outside the pair ({path}) must fail, got rc=0")
            except wp.Refusal:
                pass
            if git("rev-parse", "HEAD") != head or "secret" in git("ls-files", "--stage"):
                problems.append(f"{path}: a file outside the pair reached the index or a commit")
    return problems


def check_commit_leaves_no_stale_index_after_a_hook_rewrite() -> list[str]:
    """`git commit -- <paths>` copies the paths into the pair's index before
    the pre-commit hook runs. When the hook rewrites a file (prettier does),
    the commit and the folder get the new text but the index keeps the old,
    so the file shows as `MM`. The sandbox cannot write the index to clear
    it, and `wt:sync` then refuses the pair as dirty (temp repo, real git)."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)
        hook = main_dir / ".git" / "hooks" / "pre-commit"
        hook.write_text(
            "#!/bin/sh\n"
            'for f in $(git diff --cached --name-only); do tr a-z A-Z < "$f" > "$f.t" && mv "$f.t" "$f"'
            ' && git add "$f"; done\n',
            encoding="utf-8",
        )
        hook.chmod(0o755)
        (pair / "new.txt").write_text("abc\n", encoding="utf-8")
        rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "fmt", "--", "new.txt"])
        committed = pair_git(pair, "show", "HEAD:new.txt")
        if rc != 0 or committed != "ABC":
            problems.append(f"the hook's rewrite must reach the commit, got rc={rc}, {committed!r}")
        status = pair_git(pair, "status", "--porcelain")
        if status:
            problems.append(f"after a hook rewrite the pair must be clean, got status {status!r}")
    return problems


def make_pair_repo(td: str) -> tuple[Path, Path]:
    """A main repo with one registered worktree at tbc-wt/p1, staged change
    ready; returns (main, pair)."""
    main_dir = Path(td, "main")
    main_dir.mkdir()
    subprocess.run(["git", "-C", str(main_dir), "init", "-q", "-b", "dev"], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(main_dir), "config", k, v], check=True)
    subprocess.run(["git", "-C", str(main_dir), "commit", "-q", "--allow-empty", "-m", "init"], check=True)
    pair = Path(td, wp.PAIR_DIR, "p1")
    subprocess.run(
        ["git", "-C", str(main_dir), "worktree", "add", "-q", "-b", "feat/p1", str(pair)],
        check=True,
        capture_output=True,
    )
    return main_dir, pair


def make_other_repo(path: Path) -> None:
    path.mkdir(parents=True)
    subprocess.run(["git", "-C", str(path), "init", "-q"], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        subprocess.run(["git", "-C", str(path), "config", k, v], check=True)
    (path / "o.txt").write_text("o", encoding="utf-8")
    subprocess.run(["git", "-C", str(path), "add", "o.txt"], check=True)


def other_has_commits(path: Path) -> bool:
    return subprocess.run(["git", "-C", str(path), "rev-parse", "-q", "--verify", "HEAD"],
                          capture_output=True).returncode == 0


def check_commit_refuses_a_pair_that_points_elsewhere() -> list[str]:
    """is_listed compares strings, so a registered path that is now a
    symlink, under a symlinked tbc-wt, or whose .git file names another git
    folder would send the commit to another repo. Each must be refused
    before git runs."""
    problems = []

    def expect_refusal(case: str, main_dir: Path, other: Path) -> None:
        try:
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-m", "x"])
            problems.append(f"{case}: must be refused, got rc={rc}")
        except wp.Refusal:
            pass
        if other_has_commits(other):
            problems.append(f"{case}: the commit landed in the other repo")

    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)
        other = Path(td, "other")
        make_other_repo(other)
        shutil.rmtree(pair)
        os.symlink(other, pair, target_is_directory=True)
        expect_refusal("the pair folder is a symlink", main_dir, other)

    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)
        real_root = Path(td, "elsewhere")
        Path(td, wp.PAIR_DIR).rename(real_root)
        os.symlink(real_root, Path(td, wp.PAIR_DIR), target_is_directory=True)
        other = Path(td, "other")
        make_other_repo(other)
        expect_refusal("tbc-wt is a symlink", main_dir, other)

    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)
        other = Path(td, "other")
        make_other_repo(other)
        (pair / ".git").write_text(f"gitdir: {other / '.git'}\n", encoding="utf-8")
        expect_refusal("the pair's .git file names another git folder", main_dir, other)

    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)
        other = Path(td, "other")
        make_other_repo(other)
        (pair / ".git").unlink()
        os.symlink(other / ".git", pair / ".git", target_is_directory=True)
        expect_refusal("the pair's .git is a symlink to another git folder", main_dir, other)
    return problems


def check_commit_allows_only_listed_flags() -> list[str]:
    """Pass-through let `-F <file>` commit a file the sandbox hides as the
    message, and `-n` skip the hook. Only the listed flags pass."""
    problems = []
    ok = (
        ["-m", "a b"],
        ["-ma b"],
        ["--message", "x"],
        ["--message=x"],
        ["-a", "--all", "--amend", "--no-edit", "--allow-empty", "-q", "--quiet", "-m", "-F"],
        ["-m", "x", "--", "a.txt", "-F"],
        ["--amend", "--no-edit"],
    )
    for args in ok:
        problem = wp.commit_args_problem(args)
        if problem is not None:
            problems.append(f"{args} must be allowed: {problem}")
    bad = (
        (["-F", "/etc/passwd"], "-F"),
        (["-t", "t.txt"], "-t"),
        (["--template=t.txt"], "--template=t.txt"),
        (["--pathspec-from-file=p"], "--pathspec-from-file=p"),
        (["-n", "-m", "x"], "-n"),
        (["--no-verify", "-m", "x"], "--no-verify"),
        (["-m", "x", "a.txt"], "a.txt"),
        (["-aqm", "x"], "-aqm"),
        (["-m"], "-m"),
        (["--message"], "--message"),
        (["-h"], "-h"),
        # git refuses -a with paths only after wt:commit has added them,
        # and the sandbox cannot unstage them again.
        (["-a", "-m", "x", "--", "a.txt"], "-a"),
        (["-m", "x", "--all", "--", "a.txt"], "--all"),
    )
    for args, rejected in bad:
        problem = wp.commit_args_problem(args) or ""
        if repr(rejected) not in problem or "--allow-empty" not in problem:
            problems.append(f"{args} must be refused naming {rejected!r} and the allowed flags, got {problem!r}")
    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_repo(td)
        secret = Path(td, "secret.txt")
        secret.write_text("secret", encoding="utf-8")
        (pair / "a.txt").write_text("a", encoding="utf-8")
        subprocess.run(["git", "-C", str(pair), "add", "a.txt"], check=True)
        try:
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                wp.commit_in_pair(main_dir, "p1", ["-F", str(secret)])
            problems.append("commit_in_pair must refuse -F before git runs")
        except wp.Refusal:
            pass
        log = subprocess.run(["git", "-C", str(pair), "log", "--format=%s"], capture_output=True, text=True).stdout
        if "secret" in log:
            problems.append("-F committed the hidden file as the message")
    return problems


def check_commit_cli_keeps_git_flags_for_git() -> list[str]:
    """Every argument after the name goes to the commit step unchanged, even
    ones argparse would read as its own; a flag off the allow list, like -h,
    is refused there with rc=1."""
    problems = []
    seen: list[object] = []
    real = wp.commit
    wp.commit = lambda name, git_args: seen.append((name, git_args)) or 7
    try:
        rc = wp.main(["commit", "p1", "--amend", "--no-edit", "-m", "a b"])
    finally:
        wp.commit = real
    if rc != 7 or seen != [("p1", ["--amend", "--no-edit", "-m", "a b"])]:
        problems.append(f"main(commit ...) gave rc={rc}, calls {seen}")
    real_find = wp.find_main
    wp.find_main = lambda: Path("/nonexistent-main")
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            rc = wp.main(["commit", "p1", "-h", "--amend"])
    finally:
        wp.find_main = real_find
    if rc != 1 or "'-h' is not allowed" not in err.getvalue():
        problems.append(f"commit p1 -h gave rc={rc}, stderr {err.getvalue()!r}")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc = wp.main(["commit"])
    if rc != 1 or "pair name" not in err.getvalue():
        problems.append(f"commit with no name gave rc={rc}, stderr {err.getvalue()!r}")
    return problems


def pair_git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def make_pair_behind_dev(td: str, dev_file: str = "d.txt", pair_file: str = "p.txt") -> tuple[Path, Path]:
    """make_pair_repo, then one commit on the pair's branch and one on dev,
    so dev has a commit the branch lacks."""
    main_dir, pair = make_pair_repo(td)
    (pair / pair_file).write_text("pair\n", encoding="utf-8")
    pair_git(pair, "add", pair_file)
    pair_git(pair, "commit", "-q", "-m", "pair work")
    (main_dir / dev_file).write_text("dev\n", encoding="utf-8")
    pair_git(main_dir, "add", dev_file)
    pair_git(main_dir, "commit", "-q", "-m", "dev work")
    return main_dir, pair


def check_sync_merges_dev_into_a_registered_pair() -> list[str]:
    """The sandbox cannot run `git merge dev` in a pair, so `wt:sync` does it:
    a merge commit on the pair's branch whose second parent is dev's tip,
    with dev left alone; a second run has nothing to merge (temp repo, real
    git)."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_behind_dev(td)
        dev_tip = pair_git(main_dir, "rev-parse", "dev")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = wp.sync_in_pair(main_dir, "p1")
        if rc != 0:
            problems.append(f"sync of a clean pair behind dev gave rc={rc}")
        parents = pair_git(pair, "log", "-1", "--format=%P").split()
        if len(parents) != 2 or parents[1] != dev_tip:
            problems.append(f"HEAD must be a merge with dev's tip as second parent, parents {parents}")
        if pair_git(pair, "branch", "--show-current") != "feat/p1":
            problems.append("the merge must land on the pair's branch")
        if pair_git(main_dir, "rev-parse", "dev") != dev_tip:
            problems.append("sync must not move dev")
        if "merged dev" not in out.getvalue() or len(out.getvalue().splitlines()) > 3:
            problems.append(f"sync must print a short 'merged dev' result, got {out.getvalue()!r}")

        head = pair_git(pair, "rev-parse", "HEAD")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = wp.sync_in_pair(main_dir, "p1")
        if rc != 0 or pair_git(pair, "rev-parse", "HEAD") != head or "already" not in out.getvalue():
            problems.append(f"a second sync must change nothing and say so, got rc={rc}, {out.getvalue()!r}")
    return problems


def check_sync_refuses_before_merging() -> list[str]:
    """A merge on top of uncommitted work mixes the two, and on a detached
    HEAD it lands on no branch. Each of these, a bad name, a folder git never
    registered, and a pair whose folder now points elsewhere is refused with
    no merge made (temp repo, real git)."""
    problems = []

    def expect_refusal(case: str, main_dir: Path, name: str, want: str) -> None:
        try:
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                rc = wp.sync_in_pair(main_dir, name)
            problems.append(f"{case}: must be refused, got rc={rc}")
        except wp.Refusal as exc:
            if want not in str(exc):
                problems.append(f"{case}: refusal should mention {want!r}, got {exc}")

    def merged(pair: Path) -> bool:
        return len(pair_git(pair, "log", "-1", "--format=%P").split()) == 2

    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_behind_dev(td)
        (pair / "p.txt").write_text("edited\n", encoding="utf-8")
        expect_refusal("a modified tracked file", main_dir, "p1", "p.txt")
        pair_git(pair, "checkout", "--", "p.txt")
        (pair / "new.txt").write_text("new\n", encoding="utf-8")
        expect_refusal("an untracked file", main_dir, "p1", "new.txt")
        (pair / "new.txt").unlink()
        pair_git(pair, "switch", "-q", "--detach")
        expect_refusal("a detached HEAD", main_dir, "p1", "detached")
        pair_git(pair, "switch", "-q", "feat/p1")
        if merged(pair):
            problems.append("a refused sync made a merge")
        for name in ("../main", "P1"):
            expect_refusal(f"name {name!r}", main_dir, name, name)
        Path(td, wp.PAIR_DIR, "stray").mkdir()
        expect_refusal("an unregistered folder", main_dir, "stray", "not a worktree")

    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_behind_dev(td)
        other = Path(td, "other")
        make_other_repo(other)
        (pair / ".git").write_text(f"gitdir: {other / '.git'}\n", encoding="utf-8")
        expect_refusal("the pair's .git names another git folder", main_dir, "p1", "names")
        if other_has_commits(other):
            problems.append("a refused sync wrote to the other repo")
    return problems


def check_sync_leaves_a_conflict_for_wt_commit() -> list[str]:
    """The sandbox can edit files but cannot run `git merge --abort` or
    `git add` in a pair. So on a conflict the merge stays in progress, the
    conflicted files and the next command are printed, and after the files
    are fixed `wt:commit <name> -a --no-edit` concludes the merge (temp repo,
    real git)."""
    problems = []
    with tempfile.TemporaryDirectory() as td:
        main_dir, pair = make_pair_behind_dev(td, dev_file="same.txt", pair_file="same.txt")
        dev_tip = pair_git(main_dir, "rev-parse", "dev")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = wp.sync_in_pair(main_dir, "p1")
        said = out.getvalue() + err.getvalue()
        if rc == 0:
            problems.append("a conflicted sync must not return 0")
        if "same.txt" not in said or "pnpm wt:commit p1 -a --no-edit" not in said:
            problems.append(f"a conflict must name the file and the wt:commit command, got {said!r}")
        if "CONFLICT (add/add)" not in said:
            problems.append(f"a conflict must keep git's CONFLICT line, which says what kind it is, got {said!r}")

        def in_progress() -> bool:
            return subprocess.run(["git", "-C", str(pair), "rev-parse", "-q", "--verify", "MERGE_HEAD"],
                                  capture_output=True).returncode == 0

        if not in_progress():
            problems.append("the merge must stay in progress so the agent can finish it")

        # A second sync mid-merge must point back to the way out, not only
        # call the conflicted files uncommitted work.
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                wp.sync_in_pair(main_dir, "p1")
            problems.append("a sync while a merge is in progress must be refused")
        except wp.Refusal as exc:
            if "in progress" not in str(exc) or "pnpm wt:commit p1 -a --no-edit" not in str(exc):
                problems.append(f"a sync mid-merge must name the merge and the wt:commit command, got {exc}")

        # -a would commit the conflict markers; prettier lets most file types through.
        head = pair_git(pair, "rev-parse", "HEAD")
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-a", "--no-edit"])
            problems.append(f"concluding a merge with conflict markers left must be refused, got rc={rc}")
        except wp.Refusal as exc:
            if "same.txt" not in str(exc):
                problems.append(f"the marker refusal must name the file, got {exc}")
        if pair_git(pair, "rev-parse", "HEAD") != head or not in_progress():
            problems.append("a refused conclusion must leave the merge in progress and HEAD unmoved")

        (pair / "same.txt").write_text("both\n", encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = wp.commit_in_pair(main_dir, "p1", ["-q", "-a", "--no-edit"])
        parents = pair_git(pair, "log", "-1", "--format=%P").split()
        if rc != 0 or len(parents) != 2 or parents[1] != dev_tip:
            problems.append(f"wt:commit -a --no-edit must conclude the merge, got rc={rc}, parents {parents}")
        if pair_git(pair, "status", "--porcelain") or pair_git(pair, "show", "HEAD:same.txt") != "both":
            problems.append("the concluded merge must hold the fixed file and leave the tree clean")
    return problems


def check_sync_cli_takes_the_pair_name_only() -> list[str]:
    """`pnpm wt:sync *` runs outside the sandbox, so it takes the pair name
    and nothing else that could reach git; a refusal prints `[wt] refused`
    with rc=1."""
    problems = []
    seen: list[str] = []
    real = wp.sync
    wp.sync = lambda name: seen.append(name) or 7
    try:
        rc = wp.main(["sync", "p1"])
        if rc != 7 or seen != ["p1"]:
            problems.append(f"main(sync p1) gave rc={rc}, calls {seen}")
        for argv in (["sync", "p1", "--no-ff"], ["sync", "p1", "extra"], ["sync"]):
            seen.clear()
            try:
                with contextlib.redirect_stderr(io.StringIO()):
                    rc = wp.main(argv)
            except SystemExit as exc:
                rc = exc.code
            if rc == 0 or seen:
                problems.append(f"main({argv}) must be refused before sync runs, got rc={rc}, calls {seen}")
    finally:
        wp.sync = real
    real_find = wp.find_main
    wp.find_main = lambda: Path("/nonexistent-main")
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            rc = wp.main(["sync", "../x"])
    finally:
        wp.find_main = real_find
    if rc != 1 or "[wt] refused" not in err.getvalue():
        problems.append(f"sync ../x gave rc={rc}, stderr {err.getvalue()!r}")
    return problems


CHECKS = (
    check_sync_merges_dev_into_a_registered_pair,
    check_sync_cli_takes_the_pair_name_only,
    check_sync_leaves_a_conflict_for_wt_commit,
    check_sync_refuses_before_merging,
    check_commit_runs_git_commit_in_a_registered_pair,
    check_commit_adds_new_paths_after_double_dash,
    check_commit_leaves_no_stale_index_after_a_hook_rewrite,
    check_commit_cli_keeps_git_flags_for_git,
    check_commit_refuses_a_pair_that_points_elsewhere,
    check_commit_allows_only_listed_flags,
    check_make_env_turns_vcs_stamping_off,
    check_failing_go_env_refuses_without_a_traceback,
    check_name_accepts_a_short_slug,
    check_name_refuses_paths_and_odd_characters,
    check_target_length_budget,
    check_branch_holder_names_the_worktree,
    check_branch_holder_is_none_for_a_free_branch,
    check_is_listed_ignores_slash_and_case_spelling,
    check_is_locked_reads_the_locked_line,
    check_links_outside_finds_only_escaping_links,
    check_long_path_prefixes_once,
    check_node_version_floor,
    check_main_checkout_comes_from_the_common_dir,
    check_vendor_inputs_follow_the_engine_lock_tag,
    check_ignored_build_output_is_not_work,
    check_ignored_work_is_reported,
    check_scratch_counts_as_work_whatever_its_folder_names,
    check_leftover_is_deleted_only_once_git_let_go,
    check_delete_guard_on_real_links,
    check_run_logs_are_kept_without_overwriting,
    check_other_worktrees_inside_the_pair_are_found,
    check_disposable_names_match_whole_paths,
    check_unknown_vendor_folders_are_found,
    check_unsaved_work_on_a_real_repo,
    check_unregistered_folder_is_deleted_only_with_force_or_a_mark,
    check_failed_unpair_keeps_its_mark_only_for_an_unregistered_half,
    check_unpair_mark_round_trip,
    check_processes_using_the_pair_are_found,
    check_locked_file_is_named_and_rerun_is_offered,
    check_unpair_hint_is_the_plain_command,
)


def main() -> int:
    # Run from a git hook, an inherited GIT_DIR would point the temp-repo
    # checks' git calls at the real repo (ticket 742). GIT_CONFIG* goes too:
    # these checks pass without the sandbox's git settings, as in
    # check_merge_to_dev.py.
    for k in [k for k in os.environ if k.startswith("GIT_")]:
        del os.environ[k]
    problems = [p for check in CHECKS for p in check()]
    if not problems:
        print(f"worktree_pair.py checks ok ({len(CHECKS)} checks)")
        return 0
    for p in problems:
        print(f"  FAIL: {p}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

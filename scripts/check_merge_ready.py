#!/usr/bin/env python3
"""
check_merge_ready.py — checks that a branch is allowed to merge to dev.

Tickets are the source of truth for deferred work. The review file is the
judgment record; its Disposition table must link every `defer` to a real
open carry-forward ticket.

Agent-tooling branches: when every file the branch changed is on
`TOOLING_PATHS`, the review file is not required, because the product review
does not apply to agent-tooling files. A review file that exists is still checked. The
ticket checks below run on every branch. A ticket that was open at the merge
base still needs the review file when the branch deletes it, gives it any
status but a verified close, or changes its `Blocks:` values while it stays
open (`ticket_needs_review`). A verified close keeps the exemption.

Used by `pnpm merge-to-dev` (the only supported door into dev). Also:

    pnpm merge-ready              # check only, no merge: this checkout's copy
                                  # of this file, then dev's (scripts/gate_copy.py)
    pnpm issues:open              # list open carry-forward tickets

Phase-N branches: open tickets with `Blocks: phase-N` are listed. Merging
requires an explicit `--ack-open-blockers` (conscious opt-in), not a fake
"path mentioned in the review" check. Fix or re-block the ticket for real.

Every branch: a carry-forward ticket that this branch flips to `closed` or
`resolved` must have a `Verified by:` line after its Status line that names a
command, `<repo>@<sha>` or a `docs/reviews/` file, or the check fails
(docs/agents/issue-tracker.md, "Closing a ticket").

Every branch: open tickets that name a source file this branch actually
changed are listed as "possibly relevant". This is the answer to tickets
piling up beside a merge instead of being addressed in it. `Blocks: phase-N`
only fires on phase-N/* branches and only when someone remembered to write
the line; most review tickets are born on feat/* and fix/* branches and carry
no Blocks: at all, so they were invisible to every gate. Relevance here is
inferred from diff overlap, so it needs no new tagging.

WARN ONLY -- this never fails the merge today. It prints so the real hit rate
can be watched before it is allowed to stop anyone. See
`relevant_tickets_are_blocking` for the one-line flip to blocking.

Self-tests for the pure functions (no git, no network):

    python scripts/check_merge_ready.py --self-test
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEWS = ROOT / "docs" / "reviews"
CARRY_REL = ".scratch/carry-forward/issues"
CARRY = ROOT / CARRY_REL

# A cell is anything but an unescaped pipe. `\|` inside a cell is content --
# `feat-drift-warner-proven.md:209` writes `pnpm verify 2>&1 \| wc -l` in a
# note, and `fix-worn-item-pool-coverage.md:203` is a `defer` whose escaped
# pipe sits before its ticket path. Under a `[^|]`-only cell both rows failed
# the pattern outright and vanished, taking the ticket path with them.
_CELL = r"(?:\\\||[^|])"

# The disposition cell carries no word list. A row whose third cell is
# anything else used to fail the whole pattern and disappear silently, which
# made the `unknown disposition` branch unreachable from a table (ticket 381):
# one mistyped row among good ones was invisible, and `deferred` -- the
# natural English spelling -- is exactly that mistake. Parse permissively,
# then validate against DISPOSITIONS so the word is named in a failure.
# Leading and trailing whitespace are tolerated because Markdown renders an
# indented table as a normal one. The row pattern used to demand `^\|` while
# the candidate scan allowed `^\s*\|`, so an indented row counted toward the
# denominator, matched neither list, and slipped through the all-clean branch
# as `merge-ready: ok` -- the silent drop this file exists to end, reintroduced
# by the fix for it.
DISPOSITION_RE = re.compile(
    rf"^[ \t]*\|\s*({_CELL}+?)\s*\|\s*({_CELL}+?)\s*\|\s*({_CELL}+?)\s*\|\s*({_CELL}*?)\s*\|[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)

# Every `## Disposition` section, not just the first, and headings carrying
# trailing text (`## Disposition (round 3)`) included. `re.search` on an
# anchor demanding a bare heading read one section and skipped the rest --
# tickets 85 and 381. A reviewer who appended a second table got a green gate
# over rows nobody checked, which is the dangerous direction to be wrong in.
SECTION_RE = re.compile(r"(?ms)^## Disposition\b[^\n]*\n(.*?)(?=^## |\Z)")

# A heading at any level whose text starts with `Disposition`. `SECTION_RE`
# only sees level 2, so this is the census that makes a `### Disposition` or a
# `## Dispositions` visible instead of silently contributing no rows. All 68
# such headings in `docs/reviews/` are level 2 today, so this fires on nothing
# now and catches the shape that would otherwise vanish.
DISPOSITION_HEADING_RE = re.compile(r"(?im)^\s{0,3}#{1,6}\s+Disposition\b")

ROW_SHAPED_RE = re.compile(r"(?m)^\s*\|.*\|\s*$")
# Bold (`**Status:** open`) and plain (`Status: open`) both parse: tickets 88
# and 89 used the bold form and the anchored pattern missed them, so both
# reported as having no status and vanished from the open count and from
# `pnpm issues:open` (ticket 147). A ticket the tooling cannot see cannot block
# a merge -- silent under-reporting, the same shape as open ticket 85.
STATUS_RE = re.compile(r"(?im)^\s*\*{0,2}Status:\*{0,2}\s*(\S+)")
# `blocked` is a sub-state of open -- work waiting on a named human, not a
# merge veto. Every scan that lists or gates on open/claimed includes it:
# hiding a ticket from the tooling is how 85, 88/89 and 147 rotted, and
# merge-veto power lives in `Blocks:`, not in the status word.
OPEN_STATUSES = ("open", "claimed", "blocked")
KNOWN_STATUSES = ("open", "claimed", "blocked", "closed", "resolved", "wontfix")
# A ticket flipped to one of these on a branch must say how the close was
# checked (docs/agents/issue-tracker.md, "Closing a ticket"). `wontfix` is
# left out: it records a decision not to act, which has nothing to verify.
CLOSED_STATUSES = ("closed", "resolved")
# The value may sit on the label's line or below it -- tickets 409 and 425 put
# a command block, after a blank line, under a bare `Verified by:`. It counts
# only when it names evidence in one of the three accepted forms, so the check
# needs no list of ways to be empty (ticket 624 found that list leaking twice).
VERIFIED_BY_RE = re.compile(r"(?im)^[ \t]*\*{0,2}Verified by:\*{0,2}[ \t]*(.*)$")
MARKDOWN_HEADING_RE = re.compile(r"^#{1,6}(\s|$)")
REPO_AT_SHA_RE = re.compile(r"\b[A-Za-z0-9][\w.-]*@[0-9a-f]{7,40}\b")
REVIEW_FILE_RE = re.compile(r"\bdocs/reviews/[\w.-]+\.md\b")
CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")
# Backticks around a placeholder do not make it a command.
VERIFIED_BY_PLACEHOLDERS = frozenset({"todo", "tbd", "none", "n/a", "na", "pending"})
PLACEHOLDER_STRIP = " \t\r\n`*_-–—()[]<>.…?"

# The whole accepted disposition vocabulary. Three words, and there is no
# fourth: a Disposition row disposes of a *finding* -- fixed it, ticketed it,
# or waived it. "This axis found nothing" disposes of nothing, because there
# was no finding; it is the absence of an input, not a fourth outcome. An axis
# with no findings contributes no row and says so in its own prose.
#
# A concern that was raised and then checked and found not to be a defect IS a
# finding: it is `wontfix` with the reason.
DISPOSITIONS = ("fixed", "defer", "wontfix")
BLOCKS_RE = re.compile(r"(?im)^\s*Blocks:\s*(.+)$")
BLOCKED_BY_RE = re.compile(r"(?im)^\s*Blocked by:\s*(.+)$")
PHASE_BRANCH_RE = re.compile(r"^(phase-\d+)", re.IGNORECASE)

# ---------------------------------------------------------------------------
# Relevant-ticket check (warn only)
# ---------------------------------------------------------------------------

# THE FLIP: set this to True to make possibly-relevant tickets fail the merge
# the way `Blocks: phase-N` does. That is the whole change -- `check()` already
# routes the message to `errors` when this is on. Do not flip it until the
# printed hit rate has been watched on real merges for a while: this check
# infers relevance from a diff, so it will name tickets that only *mention* a
# file in passing, and blocking on those would train people to reach for an
# --ack flag by reflex, which is how `Blocks:` stopped being read.
relevant_tickets_are_blocking = False

# The integration branch. `merge_to_dev.py` hard-codes `dev` as the only door
# into the repo (`git checkout dev && git merge --no-ff <branch>`), so the diff
# that matters is this branch against its merge base with dev.
INTEGRATION_BRANCH = "dev"

# Agent-tooling paths: the one list of files that are an exception to this
# repo's product review (AGENTS.md, "Commits and merges"). An entry ending in
# `/` covers everything under it; any other entry is one file. A branch needs
# no review file to merge when each file it changed is on this list or is the
# branch's own review file. The owner approves every change to this list.
#
# The list lives here and not in a doc under docs/agents/ because that folder
# is on the list: a branch could then widen the list and exempt itself in the
# same diff. This file is not on the list, so a change to it gets the product
# review. `pnpm merge-to-dev` and `pnpm merge-ready` also run dev's copy of
# this file on the branch (`merge_ready_at` in scripts/gate_copy.py, ticket
# 733), so a branch's edit to either list here takes effect only once it is
# on dev. For the no-branch limit, see "Which copy of the gate code runs" in
# scripts/merge_to_dev.py.
TOOLING_PATHS = (
    ".claude/skills/",
    ".agents/skills/",
    ".claude/agents/",
    ".agents/reviews/",
    ".claude/hooks/",
    ".claude/settings.json",
    ".claude/launch.json",
    "docs/agents/",
    "docs/workflow.md",
    "AGENTS.md",
    "CLAUDE.md",
    ".scratch/carry-forward/issues/",
    ".scratch/carry-forward/notes/",
    ".scratch/carry-forward/plans/",
    ".scratch/carry-forward/map.md",
)

# The gate's own code. Never tooling, whatever TOOLING_PATHS says, so adding
# `scripts/` to the list by mistake cannot exempt a change to the gate.
GATE_PATHS = (
    "scripts/check_merge_ready.py",
    "scripts/merge_to_dev.py",
    "scripts/check_merge_to_dev.py",
    "scripts/gate_copy.py",
    "scripts/check_layout_gate.py",
    "scripts/run_verify.mjs",
    ".githooks/",
    "package.json",
)

# Directories that hold this repo's own source. Anchoring on a known set keeps
# prose like "see the rank.ts change" or a bare `sim.ts` from being read as a
# path -- an unanchored `\S+\.ts` matches most of a sentence.
SOURCE_TOP_DIRS = (
    "packages",
    "scripts",
    "src",
    "test",
    "ui",
    "data",
    "docs",
    "apps",
    "tools",
    "experiments",
)
SOURCE_EXTS = ("ts", "tsx", "py", "go", "js", "jsx", "mjs", "cjs", "mts", "cts")

# A path is <known top dir>/<anything pathlike>.<known source ext>, optionally
# written with a `./` or `/` prefix.
#
# The leading guard stops `.scratch/foo/scripts/x.py` and
# `vendor/tbc-new-fork/ui/core/sim.ts` matching on their tail: a ticket that
# means the vendored copy is not talking about a file this repo can change.
# The guard rejects `/` and `.`, so an ordinary `./scripts/x.py` was being
# dropped along with them -- silent under-reporting, the failure mode this
# file has been bitten by twice. The optional prefix group takes `./` and `/`
# back, and is stripped from the result so both spellings intersect the diff.
TICKET_PATH_RE = re.compile(
    r"(?<![\w./-])(?:\./|/)?(?P<path>(?:" + "|".join(SOURCE_TOP_DIRS) + r")/"
    r"[\w./-]*?\.(?:" + "|".join(SOURCE_EXTS) + r"))\b"
)

# A heading whose section describes work already done, or logs what people
# tried. Paths under one are history, repro commands and stack traces -- not a
# statement of what still needs fixing.
#
# The word list comes from the headings this repo's open tickets actually use,
# not from a guess. Trailing text is allowed because the real headings carry
# dates (`## Progress 2026-08-06`).
#
# `comments` is deliberately absent. Ticket 212 keeps its chosen design and a
# current acceptance decision under `## Comments`, so treating that heading as
# closed would hide live work.
CLOSED_SECTION_RE = re.compile(
    r"(?im)^(?P<hashes>\s{0,3}#{1,6})\s*"
    r"(?:resolution|resolved|progress|answer|outcome)\b"
)

# Any markdown heading, for finding where a closed section ends.
ANY_HEADING_RE = re.compile(r"(?m)^\s{0,3}(?P<hashes>#{1,6})\s")


def branch_name() -> str:
    out = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    name = out.stdout.strip()
    if not name:
        raise SystemExit("detached HEAD — check out a feature branch first")
    return name


def review_path(branch: str) -> Path:
    return REVIEWS / f"{branch.replace('/', '-')}.md"


@dataclass
class DispositionScan:
    """What every `## Disposition` section in a review file contains.

    `rows` is what the gate validates. The rest is what makes an under-read
    *visible*: `disposition rows: 9` reads identically whether it is 9 of 9 or
    9 of 61, and that ambiguity is how tickets 85 and 381 stayed open. A
    denominator plus the lines that did not parse turns a silent skip into a
    failure naming a line number.
    """

    rows: list[dict] = field(default_factory=list)
    sections: int = 0
    header_rows: int = 0
    candidates: int = 0
    unparsed: list[tuple[int, str]] = field(default_factory=list)
    disposition_headings: int = 0


def _row_cells(line: str) -> list[str]:
    """Cells of a pipe line, split on unescaped `|` only. See `_CELL`."""
    return [p.strip() for p in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def _is_header_or_separator(cells: list[str]) -> bool:
    """Neither is a finding, so neither counts toward the denominator."""
    if not cells:
        return True
    if cells[0].lower() in ("id", "---"):
        return True
    return all(c and set(c) <= {"-", ":"} for c in cells)


def scan_disposition(text: str) -> DispositionScan:
    """Every Disposition section's rows, plus what did not parse.

    Rows are concatenated across sections: a second `## Disposition (round 3)`
    table is part of the same review and its `defer` rows bind the same way.

    A row-shaped line the row pattern cannot read becomes an `unparsed` entry
    with its 1-based line number rather than disappearing. That is the whole
    point -- a 3- or 5-column table is exactly what a human reads as rows and
    what the parser cannot, so it must fail loudly instead of counting zero.
    """
    text = text.replace("\r\n", "\n")
    scan = DispositionScan()
    scan.disposition_headings = len(DISPOSITION_HEADING_RE.findall(text))

    for m in SECTION_RE.finditer(text):
        scan.sections += 1
        body = m.group(1)
        line_offset = text[: m.start(1)].count("\n")

        for match in DISPOSITION_RE.finditer(body):
            fid, axis, disp, note = (g.strip() for g in match.groups())
            # One classifier, shared with the candidate walk below. These were
            # two separately-worded rules and they disagreed: a row this loop
            # skipped could be a line the walk thought parseable, so it landed
            # in neither list and disappeared.
            if _is_header_or_separator([fid, axis, disp, note]):
                continue
            scan.rows.append(
                {"id": fid, "axis": axis, "disposition": disp.lower(), "note": note}
            )

        # Walk the body by line rather than searching for each matched line's
        # text: two identical rows in one section (a repeated separator, or a
        # row duplicated across rounds) both resolve to the first occurrence
        # under `str.index`, so a FAIL would name the wrong line -- the exact
        # "message names the wrong cause" defect this reporting exists to end.
        for offset, raw in enumerate(body.split("\n")):
            if not ROW_SHAPED_RE.match(raw):
                continue
            line_no = line_offset + offset + 1
            cells = _row_cells(raw)
            if _is_header_or_separator(cells):
                if cells and cells[0].lower() == "id":
                    scan.header_rows += 1
                continue
            scan.candidates += 1
            if not DISPOSITION_RE.match(raw.strip()):
                scan.unparsed.append((line_no, raw.strip()))

    return scan


def parse_disposition(text: str) -> list[dict]:
    return scan_disposition(text).rows


def invalid_disposition_rows(rows: list[dict]) -> list[dict]:
    """Rows whose disposition is not one of the three accepted words.

    Pure -- no git, no IO. An empty or whitespace-only cell counts as invalid
    rather than as a quiet pass: the row pattern accepts a whitespace-only
    cell, so stripping it to nothing must not read as "no objection".
    """
    return [r for r in rows if r["disposition"].strip() not in DISPOSITIONS]


def ticket_path_from_note(note: str) -> Path | None:
    for pat in (
        r"`((?:\.scratch/)?[^`]+/issues/\d+-[^`]+\.md)`",
        r"((?:\.scratch/)?[\w./-]+/issues/\d+-[\w.-]+\.md)",
    ):
        m = re.search(pat, note)
        if m:
            p = Path(m.group(1))
            return p if p.is_absolute() else ROOT / p
    return None


def read_status(path: Path | None = None, path_text: str | None = None) -> str | None:
    """Status of a ticket, from a path or from text already in hand.

    `path_text` exists so the relevant-ticket scan can read each ticket once
    instead of once for the status and again for the body. Existing callers
    pass a path positionally and are unaffected.
    """
    if path_text is None:
        if path is None:
            raise ValueError("read_status needs a path or path_text")
        path_text = path.read_text(encoding="utf-8", errors="replace")
    m = STATUS_RE.search(path_text)
    return m.group(1).lower().strip("*_`") if m else None


def closed_without_verification(old_text: str | None, new_text: str) -> bool:
    """True when a ticket flips to closed/resolved with no `Verified by:` line
    after its Status line. Pure -- no git, no IO.

    `old_text` is the ticket at the merge base, or None when the branch adds
    it. Only the flip is judged: a ticket already closed at the base predates
    the rule, and failing every branch over it would make the gate noise.
    """
    new_status = read_status(path_text=new_text)
    if new_status not in CLOSED_STATUSES:
        return False
    if old_text is not None and read_status(path_text=old_text) in CLOSED_STATUSES:
        return False
    status_m = STATUS_RE.search(new_text)
    assert status_m is not None  # new_status was read from this match
    return not any(
        _names_evidence(_verified_by_lines(new_text, m))
        for m in VERIFIED_BY_RE.finditer(new_text, status_m.end())
    )


def _names_evidence(value: list[str]) -> bool:
    """True when a `Verified by:` value holds a command (text in backticks or
    a code block), `<repo>@<sha>`, or a review file under `docs/reviews/`. A
    command that is only a placeholder word or punctuation does not count."""
    prose: list[str] = []
    commands: list[str] = []
    block: list[str] | None = None
    for line in value:
        if line.startswith("```"):
            if block is None:
                block = []
                continue
            commands.append("\n".join(block))
            block = None
        elif block is not None:
            block.append(line)
        else:
            prose.append(line)
    if block is not None:
        commands.append("\n".join(block))  # a fence the value never closed
    text = "\n".join(prose)
    commands += CODE_SPAN_RE.findall(text)
    if REPO_AT_SHA_RE.search(text) or REVIEW_FILE_RE.search(text):
        return True
    for command in commands:
        word = command.strip(PLACEHOLDER_STRIP).casefold()
        if word and word not in VERIFIED_BY_PLACEHOLDERS:
            return True
    return False


def _verified_by_lines(text: str, label: re.Match[str]) -> list[str]:
    """The text a `Verified by:` label holds: the rest of its own line, then
    the lines below it up to a blank line or a heading. When its own line is
    empty, blank lines before the first line below are skipped. A code block
    is read to its closing fence, blank lines and all. A header line -- any
    line before the file's first blank line -- is never part of the value."""
    lines = [line.rstrip("\r") for line in text.split("\n")]
    blanks = [i for i, line in enumerate(lines) if not line.strip()]
    header_end = blanks[0] if blanks else len(lines)
    rest = label.group(1).strip(" \t\r*")
    out = [rest] if rest else []
    i = text.count("\n", 0, label.start()) + 1
    if not rest:
        while i < len(lines) and not lines[i].strip():
            i += 1
    if i < header_end:
        return out  # the lines below are other headers, with their own values
    while i < len(lines):
        s = lines[i].strip()
        if not s or MARKDOWN_HEADING_RE.match(s):
            break
        out.append(s)
        i += 1
        if s.startswith("```"):
            while i < len(lines):
                out.append(lines[i].strip())
                i += 1
                if out[-1].startswith("```"):
                    break
    return out


def unparseable_status_tickets() -> list[tuple[Path, str]]:
    """Tickets whose status cannot be read, or reads as something unknown.

    The widened pattern above fixes the two formats that exist today; this is
    what stops the next unusual one disappearing the same way. Treating an
    unreadable status as absent is what made tickets 88 and 89 invisible to
    every gate that consumes them, so it is an error rather than a shrug.
    """
    bad = []
    for path in iter_issue_files():
        status = read_status(path)
        if status is None:
            bad.append((path, "no Status: line found"))
        elif status not in KNOWN_STATUSES:
            bad.append((path, f"unknown status {status!r}"))
    return bad


def iter_issue_files() -> list[Path]:
    """Only carry-forward tickets — not nested worktree / scratch copies."""
    if not CARRY.is_dir():
        return []
    return sorted(p for p in CARRY.glob("*.md") if is_ticket_file(p))


def is_ticket_file(path: Path) -> bool:
    """A ticket is a regular file. A symlink is not a ticket, in the working
    tree or in git (mode 120000): replacing an open ticket with a link to a
    closed one would otherwise read as a verified close (finding F2-1), so
    every ticket reader treats a link as absent, which for an open ticket is
    a deletion."""
    return path.is_file() and not path.is_symlink()


# The `git ls-tree` mode of a symlink, which `is_ticket_file` rejects.
GIT_SYMLINK_MODE = "120000"


def open_blockers_for_phase(phase: str) -> list[tuple[Path, str]]:
    found = []
    phase_l = phase.lower()
    for path in iter_issue_files():
        text = path.read_text(encoding="utf-8")
        status_m = STATUS_RE.search(text)
        if not status_m or status_m.group(1).lower().strip("*_`") not in OPEN_STATUSES:
            continue
        if phase_l not in blocks_values(text):
            continue
        title = next(
            (ln.strip("# ").strip() for ln in text.splitlines() if ln.strip()),
            path.name,
        )
        found.append((path, title))
    return found


def extract_ticket_paths(ticket_text: str) -> set[str]:
    """Source file paths a ticket names, as posix strings. Pure -- no git, no IO.

    Deliberately generous. Under-reporting is the failure mode this file keeps
    getting bitten by (tickets 88/89 vanishing, ticket 147): a ticket the gate
    cannot see cannot warn about anything, whereas a ticket named in error
    costs one glance to dismiss -- which is why the report prints the matched
    path next to every hit.

    Not filtered:

    - Paths inside fenced code blocks or in a `python scripts/foo.py` repro
      command. Half of those are the ticket's real subject and the other half
      are how you reproduce it, and nothing in the text separates the two.
    - Paths that no longer exist on disk. A ticket about a file that a branch
      *deletes* is exactly the relevant case.

    Filtered: elided paths (`ui/.../upgrades_tab.tsx`). The `...` is prose
    standing in for a directory nobody wanted to type; it matches no real file.

    Filtered: Resolution/Progress/Answer sections, which say where a fix
    already landed. Each such section is cut only as far as the next heading
    at the same level or higher -- NOT to the end of the file. Truncating the
    tail looked simpler and was wrong: ticket 156 opens a mid-ticket aside at
    line 39 of 910 and keeps its unmet acceptance criteria below it, so a
    tail cut discarded the ticket's own live work. Under-reporting is the
    failure this file keeps getting bitten by; a section skip cannot swallow
    anything that comes after the section ends.
    """
    return {p for p in TICKET_PATH_RE.findall(open_body(ticket_text)) if "/..." not in p}


def open_body(ticket_text: str) -> str:
    """`ticket_text` with each closed section removed. Pure -- no git, no IO.

    A closed section runs from its heading to the next heading at the same
    level or higher. A deeper heading inside it (a dated `### 2026-08-14`
    under `## Progress`) belongs to the section and goes with it.
    """
    out = []
    pos = 0
    for m in CLOSED_SECTION_RE.finditer(ticket_text):
        if m.start() < pos:
            continue
        out.append(ticket_text[pos : m.start()])
        level = len(m.group("hashes").strip())
        pos = len(ticket_text)
        for nxt in ANY_HEADING_RE.finditer(ticket_text, m.end()):
            if len(nxt.group("hashes")) <= level:
                pos = nxt.start()
                break
    out.append(ticket_text[pos:])
    return "\n".join(out)


def relevant_paths(changed_files: set[str], ticket_paths: set[str]) -> list[str]:
    """Which of a ticket's paths the branch touched. Pure -- no git, no IO.

    Set intersection, so cost is O(len(ticket_paths)) per ticket rather than
    anything walking the diff; the diff is hashed once by the caller.

    Both sides are normalized to posix. `git diff --name-only` already emits
    forward slashes on Windows, but tickets are handwritten and a Windows
    backslash in one would otherwise silently never match.

    Matching is case-insensitive. Windows and macOS filesystems are, so a
    ticket writing `Packages/Core/Src/Rank.ts` means the same file git reports
    as `packages/core/src/rank.ts`. Comparing raw strings dropped that match
    silently. The reported path is the one git used, not the ticket's casing.

    Two changed files differing only by case both get reported. Keeping one
    and dropping the other would under-report a file the branch really did
    change, which is the failure this file guards against hardest.
    """
    by_fold: dict[str, list[str]] = {}
    for changed in changed_files:
        by_fold.setdefault(changed.replace("\\", "/").casefold(), []).append(changed)
    hits = set()
    for p in ticket_paths:
        hits.update(by_fold.get(p.replace("\\", "/").casefold(), ()))
    return sorted(hits)


def _merge_base(branch: str, integration: str, root: Path) -> tuple[str, str | None]:
    """(merge base sha of `branch` and `integration`, reason it is unknown)."""
    if not branch:
        return "", "no current branch (detached HEAD?)"
    if branch == integration:
        return "", f"already on {integration}"
    try:
        # The full ref name: a tag named `dev` would win over the branch.
        base = subprocess.run(
            ["git", "merge-base", f"refs/heads/{integration}", branch],
            cwd=root,
            capture_output=True,
            text=True,
        )
    except OSError as exc:  # git missing from PATH entirely
        return "", f"could not run git: {exc}"
    if base.returncode != 0 or not base.stdout.strip():
        # Most often: no local `dev` (fresh clone that only fetched main), or
        # the branch and dev share no history.
        return "", (
            f"no merge base between {integration} and {branch} "
            f"(is there a local {integration}?)"
        )
    return base.stdout.strip(), None


def is_device(path: Path) -> bool:
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return False
    return stat.S_ISCHR(mode) or stat.S_ISBLK(mode)


# The paths the agent sandbox leaves as empty files: the 17 seen in tickets
# 709 and 713, and those in the main folder's ignored files on 2026-12-07.
# They name Claude Code's write-protected paths, so a Claude Code update can
# add one; the merge then refuses again, naming no lost work, and the fix is
# to add the name here. scripts/verify_cache.mjs reads this list from this
# file, so keep one quoted path per line.
SANDBOX_STUBS = frozenset(
    {
        ".bash_profile",
        ".bashrc",
        ".gitconfig",
        ".gitmodules",
        ".idea",
        ".mcp.json",
        ".profile",
        ".ripgreprc",
        ".vscode",
        ".zprofile",
        ".zshrc",
        ".claude/commands",
        ".claude/loop.md",
        ".claude/output-styles",
        ".claude/routines",
        ".claude/scheduled_tasks.json",
        ".claude/settings.local.json",
        ".claude/workflows",
        ".env.development",
        ".env.development.local",
        ".env.local",
        ".env.production",
        ".env.production.local",
        ".env.test",
        ".env.test.local",
        ".yarnrc",
        ".yarnrc.yml",
        "bunfig.toml",
        "package-lock.json",
        "yarn.lock",
    }
)


def holds_no_work(root: Path, rel: str) -> bool:
    """Whether untracked `rel` under `root` is a sandbox mount and not work.

    Inside the agent sandbox each mount is a device (ticket 709); git cannot
    track a device, so any path counts. Outside it the mount point is left
    as an empty regular file (ticket 713). An empty file can be work, such
    as a new `.gitkeep`, so only the known stub paths count.
    """
    path = root / rel
    if is_device(path):
        return True
    if rel not in SANDBOX_STUBS:
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and st.st_size == 0


@dataclass(frozen=True)
class BranchChanges:
    """What a branch changed since its merge base with dev (`read_changes`)."""

    root: Path
    branch: str
    base: str
    # True when the branch is checked out at `root`: the new side of every
    # file is then the working tree, so that `--check-only` on a dirty tree
    # previews what the gate says once the changes are committed. For any
    # other branch (`--branch X` from another checkout) it is the branch tip.
    from_tree: bool
    names: frozenset[str]

    def old_text(self, rel: str) -> str | None:
        return _git_show(self.root, self.base, rel)

    def new_text(self, rel: str) -> str | None:
        """`rel` on the branch, or None when the branch deletes it."""
        if not self.from_tree:
            return _git_show(self.root, self.branch, rel)
        path = self.root / rel
        if not is_ticket_file(path):
            return None
        return path.read_text(encoding="utf-8", errors="replace")

    def tickets(self) -> list[str]:
        """The changed carry-forward tickets: top-level `.md` files only, the
        same set `iter_issue_files()` scans."""
        return sorted(
            rel for rel in self.names
            if rel.endswith(".md") and Path(rel).parent.as_posix() == CARRY_REL
        )


def read_changes(
    branch: str, integration: str = INTEGRATION_BRANCH, root: Path = ROOT
) -> tuple[BranchChanges | None, str | None]:
    """The files this branch changed since it forked from the integration
    branch, read once per gate run. Returns (changes, reason they could not
    be read).

    Read-only: `git merge-base`, `git branch --show-current`, `git diff
    --name-only` and, when the branch is checked out, `git ls-files
    --others`, `git diff --cached` and `git ls-files -v`; nothing that writes
    a ref, an index or an object. When a file's staged copy differs from its
    working copy, or git is set to ignore changes to a file's working copy,
    it exits with a message naming the file. An untracked
    file that `holds_no_work` is left out, as `pnpm merge-to-dev` leaves it
    out of its clean-tree check.

    Diffing against the merge base rather than the branch tip is what keeps
    this honest -- a plain `git diff dev` would also list every file that
    changed *on dev* since the fork, and blame this branch for all of them.

    `--no-renames` lists both sides of a rename. With rename detection on (the
    git default), moving `packages/x.ts` to `docs/agents/x.md` lists only the
    new path, and every caller would miss the product file the branch deleted.

    Every failure degrades to a reason string, and callers fail closed on it:
    `check()` then requires the review file, and skips the relevant-ticket
    scan, which stays warn-only. A git failure, as in a detached HEAD or a
    fresh clone with no local `dev`, never fails the merge by itself.
    """
    base, why = _merge_base(branch, integration, root)
    if why:
        return None, why
    current = subprocess.run(
        ["git", "branch", "--show-current"], cwd=root, capture_output=True, text=True
    ).stdout.strip()
    from_tree = branch == current
    diff = ["git", "diff", "--name-only", "--no-renames"]
    if from_tree:
        listings = (
            [*diff, base],
            ["git", "ls-files", "--others", "--exclude-standard"],
            [*diff, "--cached"],
            diff,
        )
    else:
        listings = ([*diff, base, branch],)
    listed: list[set[str]] = []
    for argv in listings:
        out = subprocess.run(argv, cwd=root, capture_output=True, text=True)
        if out.returncode != 0:
            return None, f"{' '.join(argv[:2])} failed: {out.stderr.strip()}"
        listed.append({ln.strip() for ln in out.stdout.splitlines() if ln.strip()})
    names = listed[0]
    if from_tree:
        changed, untracked, staged, unstaged = listed
        names = changed | {rel for rel in untracked if not holds_no_work(root, rel)}
        # Plain `git commit` takes a file's staged copy, but this repo's
        # pre-commit hook can commit the rest of a partly staged file too
        # (AGENTS.md, "Commits and merges"), so neither copy is a safe guess.
        # A real merge never meets this: it refuses a dirty tree first.
        partly = sorted(staged & (unstaged | untracked))
        if partly:
            raise SystemExit(
                "FAIL: the staged copy differs from the working copy of: "
                + ", ".join(partly)
                + ". The gate cannot tell which copy the next commit takes. Stage "
                "all of each file (git add) or unstage it (git restore --staged), "
                "then run the check again."
            )
        # git does not report a working-copy change to a file marked
        # skip-worktree or assume-unchanged (`git ls-files -v` tag S, or a
        # lower-case tag), so a commit that closes a ticket could hide behind
        # a working copy that still reads open (finding F2-2). The gate reads
        # tickets and the review file from the working tree, so any mark is
        # refused; nothing in this repo sets one.
        tags = subprocess.run(
            ["git", "ls-files", "-v"], cwd=root, capture_output=True, text=True
        )
        if tags.returncode != 0:
            return None, f"git ls-files -v failed: {tags.stderr.strip()}"
        hidden = sorted(
            ln[2:] for ln in tags.stdout.splitlines() if ln[:1] == "S" or ln[:1].islower()
        )
        if hidden:
            raise SystemExit(
                "FAIL: git is set to ignore changes to the working copy of: "
                + ", ".join(hidden)
                + " (git update-index --skip-worktree or --assume-unchanged), so "
                "the gate cannot tell whether that copy is the committed one. Run "
                "git update-index --no-skip-worktree <file>, then git update-index "
                "--no-assume-unchanged <file>, and run the check again."
            )
    return BranchChanges(root, branch, base, from_tree, frozenset(names)), None


# A ticket in one of these is not open. Any other status, an unreadable one
# included, counts as open, so a ticket the gate cannot read is treated as open.
NOT_OPEN_STATUSES = (*CLOSED_STATUSES, "wontfix")


def blocks_values(text: str) -> set[str]:
    """The values on every `Blocks:` line of a ticket, lower case. Pure. The
    one reader of `Blocks:`, so the phase scan and the ticket rule agree."""
    return {
        b.strip().lower()
        for m in BLOCKS_RE.finditer(text)
        for b in m.group(1).split(",")
        if b.strip()
    }


def ticket_needs_review(old_text: str, new_text: str | None) -> bool:
    """True when a ticket open at the merge base (`old_text`) is deleted
    (`new_text` None), leaves `OPEN_STATUSES` by any route but a verified
    close, or stays open with its `Blocks:` values removed or changed. Pure.

    A verified close is ordinary ticket work: `closed_without_verification`
    judges it on every branch, and a closed ticket blocks no phase, so a
    `Blocks:` edit made with it changes nothing. Any other edit of an open
    ticket is ordinary ticket work too."""
    if read_status(path_text=old_text) in NOT_OPEN_STATUSES:
        return False
    if new_text is None:
        return True
    new_status = read_status(path_text=new_text)
    if new_status in CLOSED_STATUSES:
        return closed_without_verification(old_text, new_text)
    if new_status not in OPEN_STATUSES:
        return True
    old_blocks = blocks_values(old_text)
    return bool(old_blocks) and blocks_values(new_text) != old_blocks


def tickets_needing_review(changes: BranchChanges) -> set[str]:
    """The changed carry-forward tickets that `ticket_needs_review` flags,
    as repo-relative paths.

    Every ticket check reads the tickets that are open, so a ticket that is
    deleted or taken out of open drops out of all of them, and a ticket whose
    `Blocks:` values change stops blocking its phase. The review file is then
    the only check left, so such a ticket counts as a product change
    (`product_files`).
    """
    found = set()
    for rel in changes.tickets():
        old_text = changes.old_text(rel)
        if old_text is None:
            continue  # added on this branch
        if ticket_needs_review(old_text, changes.new_text(rel)):
            found.add(rel)
    return found


def _on_list(path: str, entries: tuple[str, ...]) -> bool:
    return any(path == e or (e.endswith("/") and path.startswith(e)) for e in entries)


def is_tooling_path(path: str, tooling: tuple[str, ...] = TOOLING_PATHS) -> bool:
    """True when `path` is on `tooling` and is not gate code. Pure."""
    return _on_list(path, tooling) and not _on_list(path, GATE_PATHS)


def review_exemption_reason(
    changed: set[str],
    why_unknown: str | None,
    review_rel: str,
    needing_review: set[str] = frozenset(),
) -> str | None:
    """Why this branch may merge with no review file, or None when it needs one.

    Pure. Fails closed: when the changed files are unknown, or there are none,
    the review file is required as before. `review_rel` is the branch's own
    review file, which counts as tooling so that a review record does not turn
    a tooling branch into a mixed one. `needing_review` is the
    `tickets_needing_review` result.
    """
    if why_unknown or not changed:
        return None
    if not product_files(changed, review_rel, needing_review):
        return (
            f"every one of the {len(changed)} changed file(s) is agent tooling "
            f"(TOOLING_PATHS in scripts/check_merge_ready.py)"
        )
    return None


def product_files(
    changed: set[str], review_rel: str, needing_review: set[str] = frozenset()
) -> list[str]:
    """The changed files that are not agent tooling, sorted. Pure.

    A ticket in `needing_review` is listed although its folder is tooling:
    see `tickets_needing_review`.
    """
    return sorted(
        p for p in changed
        if p in needing_review or not (is_tooling_path(p) or p == review_rel)
    )


def _git_show(root: Path, ref: str, rel: str) -> str | None:
    """Ticket `rel` at `ref`, or None when it is absent there or is a
    symlink (`is_ticket_file`)."""
    mode = subprocess.run(
        ["git", "ls-tree", ref, "--", rel], cwd=root, capture_output=True, text=True
    ).stdout
    if mode.startswith(GIT_SYMLINK_MODE + " "):
        return None
    out = subprocess.run(
        ["git", "show", f"{ref}:{rel}"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return out.stdout if out.returncode == 0 else None


def tickets_closed_without_verification(changes: BranchChanges) -> list[str]:
    """Carry-forward tickets this branch flips to closed/resolved with no
    `Verified by:` line, as repo-relative paths. The old side is the merge
    base with dev; a ticket absent there is new on this branch."""
    flagged = []
    for rel in changes.tickets():
        new_text = changes.new_text(rel)
        if new_text is None:
            continue  # deleted on the branch
        if closed_without_verification(changes.old_text(rel), new_text):
            flagged.append(rel)
    return flagged


TICKET_NUMBER_RE = re.compile(r"^(\d+)-.*\.md$")


def ticket_number_clashes(
    added: set[str], merged: set[str]
) -> list[tuple[str, list[str]]]:
    """Each ticket in `added` whose number another ticket in `merged` also
    has, with those other tickets. Pure: both sides are file names in the
    carry-forward folder. Numbers compare as integers, so `08-x` clashes
    with `8-y`. Only `added` is judged, so duplicates already on dev (ticket
    832) do not fail every branch."""
    by_number: dict[int, list[str]] = {}
    for name in merged | added:
        m = TICKET_NUMBER_RE.match(name)
        if m:
            by_number.setdefault(int(m[1]), []).append(name)
    clashes = []
    for name in sorted(added):
        m = TICKET_NUMBER_RE.match(name)
        if not m:
            continue
        others = sorted(n for n in by_number[int(m[1])] if n != name)
        if others:
            clashes.append((name, others))
    return clashes


def _ticket_names_at(root: Path, ref: str) -> set[str] | None:
    """The carry-forward tickets' file names at `ref`, or None when git
    cannot list them. A symlink is not a ticket (`is_ticket_file`)."""
    out = subprocess.run(
        ["git", "ls-tree", ref, "--", f"{CARRY_REL}/"],
        cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if out.returncode != 0:
        return None
    names = set()
    for line in out.stdout.splitlines():
        meta, _, path = line.partition("\t")
        mode, kind, _ = meta.split(" ", 2)
        if kind == "blob" and mode != GIT_SYMLINK_MODE and path.endswith(".md"):
            names.add(Path(path).name)
    return names


def ticket_number_problems(changes: BranchChanges) -> tuple[list[str], str | None]:
    """The tickets this branch adds whose number another ticket in the merge
    result has, as error lines; or the reason the check could not run.

    The merge result's tickets are dev's, less the ones the branch deleted,
    plus the branch's. Two branches that each copy `NEXT` file the same
    number under different names, which git merges with no conflict.
    """
    base = _ticket_names_at(changes.root, changes.base)
    dev = _ticket_names_at(changes.root, f"refs/heads/{INTEGRATION_BRANCH}")
    if changes.from_tree:
        branch = {p.name for p in iter_issue_files()}
    else:
        branch = _ticket_names_at(changes.root, changes.branch)
    if base is None or dev is None or branch is None:
        return [], "git ls-tree could not list the tickets"
    merged = (dev - (base - branch)) | branch
    return [
        f"{CARRY_REL}/{name} has the number of another ticket in the merge "
        f"result: {', '.join(others)}. Renumber it from {INTEGRATION_BRANCH}'s "
        f"NEXT (docs/agents/issue-tracker.md)"
        for name, others in ticket_number_clashes(branch - base, merged)
    ], None


def relevant_open_tickets(
    changed_files: set[str],
) -> list[tuple[Path, str, list[str]]]:
    """Open/claimed tickets naming a file in `changed_files`.

    (path, title, matched paths) so the report can show *why* each one matched.
    """
    found = []
    for path in iter_issue_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        status = read_status(path_text=text)
        if status not in OPEN_STATUSES:
            continue
        matched = relevant_paths(changed_files, extract_ticket_paths(text))
        if not matched:
            continue
        title = next(
            (ln.strip("# ").strip() for ln in text.splitlines() if ln.strip()),
            path.name,
        )
        found.append((path, title, matched))
    return found


def list_open_carry_forward() -> list[tuple[Path, str, str, str]]:
    out = []
    for path in iter_issue_files():
        status = read_status(path) or "?"
        if status not in OPEN_STATUSES:
            continue
        text = path.read_text(encoding="utf-8")
        blocks = ", ".join(sorted(blocks_values(text))) or "(none)"
        blocked_m = BLOCKED_BY_RE.search(text)
        blocked_by = blocked_m.group(1).strip() if blocked_m else "(unset)"
        out.append((path, status, blocks, blocked_by))
    return out


def review_file_errors(review: Path) -> list[str]:
    """Check the review file's Disposition table: print what was parsed and
    return the errors. `review` must exist."""
    errors: list[str] = []
    text = review.read_text(encoding="utf-8")
    scan = scan_disposition(text)
    rows = scan.rows

    denominator = (
        f"disposition rows: {len(rows)} parsed of {scan.candidates} "
        f"row-shaped lines in {scan.sections} section(s)"
    )

    # See scan_disposition's docstring on why an unparsed row is reported by
    # line number rather than counted as zero.
    for line_no, raw in scan.unparsed:
        errors.append(f"line {line_no}: disposition row not parsed — {raw!r}")

    # See DISPOSITION_HEADING_RE.
    if scan.disposition_headings > scan.sections:
        errors.append(
            f"{scan.disposition_headings} heading(s) start with 'Disposition' "
            f"but only {scan.sections} '## Disposition' section(s) were parsed"
        )

    # A candidate that reached neither list is a row nobody checked. The
    # denominator would show it (`0 parsed of 1`) and every other branch would
    # still pass, so say it outright rather than trusting a reader to notice.
    leaked = scan.candidates - len(rows) - len(scan.unparsed)
    if leaked > 0:
        errors.append(
            f"{leaked} row-shaped line(s) were neither parsed nor reported — "
            f"{scan.candidates} candidate(s), {len(rows)} parsed, "
            f"{len(scan.unparsed)} reported unparsed"
        )

    if scan.sections == 0:
        errors.append(
            "review has no ## Disposition section "
            f"(rows: {'|'.join(DISPOSITIONS)}; defer must link a ticket path)"
        )
    elif scan.header_rows == 0:
        # The header row is the only signal separating "the author had nothing
        # to report" from "the author forgot the table". Keeping it mandatory
        # is what preserves the missing-table check; the template always writes
        # it, so an all-clean review costs its author nothing.
        errors.append(
            "## Disposition section has no table — write the header row "
            "(`| ID | Axis | Disposition | Ticket / note |`) and its separator "
            "even when there are no findings"
        )
    elif not rows and not scan.unparsed and scan.candidates == 0:
        # Every axis clean. A row disposes of a finding, so no findings means
        # no rows -- that is a pass, not an empty table to complain about.
        print(f"{denominator} (no findings)")
    else:
        print(denominator)
        for row in rows:
            disp = row["disposition"]
            if disp == "defer":
                tpath = ticket_path_from_note(row["note"])
                if not tpath:
                    errors.append(
                        f"{row['id']}: defer with no ticket path — {row['note']!r}"
                    )
                    continue
                rel = tpath.relative_to(ROOT).as_posix()
                if not is_ticket_file(tpath):
                    errors.append(f"{row['id']}: defer ticket missing: {rel}")
                    continue
                status = read_status(tpath)
                if status not in OPEN_STATUSES:
                    errors.append(
                        f"{row['id']}: {rel} has Status: {status!r} "
                        f"(defer tickets must be open|claimed)"
                    )
                else:
                    print(f"  ok  {row['id']}: defer -> {rel} ({status})")
            elif disp in DISPOSITIONS:
                print(f"  ok  {row['id']}: {disp}")
            else:
                errors.append(
                    f"{row['id']}: unknown disposition {disp!r} "
                    f"(accepted: {', '.join(DISPOSITIONS)})"
                )
    return errors


def check(
    branch: str | None = None,
    review: Path | None = None,
    ack_open_blockers: bool = False,
) -> int:
    """Return 0 if the branch may merge to dev."""
    branch = branch or branch_name()
    review = review or review_path(branch)
    if not review.is_absolute():
        review = ROOT / review
    errors: list[str] = []

    review_rel = review.relative_to(ROOT).as_posix()
    print(f"branch: {branch}")
    print(f"review: {review_rel}")

    # The changed files decide whether a review file is required, so read
    # them before the review. Later checks reuse this result.
    changes, why_not = read_changes(branch)
    changed = set(changes.names) if changes else set()
    needing_review = tickets_needing_review(changes) if changes else set()
    exemption = review_exemption_reason(changed, why_not, review_rel, needing_review)

    # An ignored review file is on disk but would not be merged.
    review_ignored = review.is_file() and subprocess.run(
        ["git", "check-ignore", "-q", "--", review_rel], cwd=ROOT
    ).returncode == 0
    if review_ignored:
        print(
            f"FAIL: {review_rel} is ignored by git, so the merge would not "
            f"include it; change the ignore rule so it does not match the file, "
            f"then commit the file",
            file=sys.stderr,
        )
        return 1
    if not review.is_file() and not exemption:
        for rel in sorted(needing_review):
            print(
                f"needs the review file: {rel} was open at the merge base, and "
                f"this branch deletes it, gives it a status that is not a "
                f"verified close, or changes its Blocks: values"
            )
        print(
            f"FAIL: missing review — run pre-merge-review; expected "
            f"{review_rel}",
            file=sys.stderr,
        )
        return 1
    if review.is_file():
        errors.extend(review_file_errors(review))
    else:
        print(f"review not required: {exemption}")

    unparseable = unparseable_status_tickets()
    if unparseable:
        print("\ntickets with an unreadable Status:")
        for path, why in unparseable:
            rel = path.relative_to(ROOT).as_posix()
            print(f"  - {rel} — {why}")
            errors.append(f"{rel}: {why} (a ticket the gate cannot read cannot block a merge)")

    closed_bare = tickets_closed_without_verification(changes) if changes else []
    if not changes:
        print(f"\nticket-closing check skipped: {why_not}")
    elif closed_bare:
        print("\ntickets closed on this branch with no Verified by: evidence:")
        for rel in closed_bare:
            print(f"  - {rel}")
            errors.append(
                f"{rel}: Status flipped to closed/resolved with no `Verified by:` "
                f"line after it naming a command in backticks, <repo>@<sha> or a "
                f"docs/reviews/ file (docs/agents/issue-tracker.md)"
            )
    else:
        print("\nno ticket closed on this branch without Verified by: evidence")

    if changes:
        clashes, why_no_numbers = ticket_number_problems(changes)
        if why_no_numbers:
            print(f"\nticket number check skipped: {why_no_numbers}")
        elif clashes:
            print("\ntickets this branch adds whose number is taken:")
            for line in clashes:
                print(f"  - {line}")
            errors.extend(clashes)
        else:
            print("no ticket number this branch adds is taken")

    phase_m = PHASE_BRANCH_RE.match(branch)
    if phase_m:
        phase = phase_m.group(1).lower()
        blockers = open_blockers_for_phase(phase)
        if blockers:
            print(f"\nopen tickets with Blocks: {phase}:")
            for path, title in blockers:
                print(f"  - {path.relative_to(ROOT).as_posix()} — {title}")
            if not ack_open_blockers:
                errors.append(
                    f"{len(blockers)} open Blocks: {phase} ticket(s). "
                    f"Close/re-block them, or merge with --ack-open-blockers "
                    f"to proceed consciously."
                )
            else:
                print("  (--ack-open-blockers: proceeding with these still open)")
        else:
            print(f"\nno open Blocks: {phase} tickets")

    # Possibly-relevant tickets: runs on EVERY branch, not just phase-N/*.
    # feat/* and fix/* branches are where most review tickets are born and
    # where none of them carry a `Blocks:` line, so this is the only check
    # that sees them. `changed` was read at the top of this function.
    if why_not:
        # Never an error while this is advisory -- say what is not known and
        # carry on, rather than failing a merge over a git state question.
        print(f"\nrelevant-ticket check skipped: {why_not}")
    else:
        relevant = relevant_open_tickets(changed)
        print(
            f"\nchanged vs {INTEGRATION_BRANCH} merge base: {len(changed)} file(s)"
        )
        if relevant:
            print(f"open tickets naming a file this branch changed ({len(relevant)}):")
            for path, title, matched in relevant:
                print(f"  - {path.relative_to(ROOT).as_posix()} — {title}")
                for hit in matched:
                    print(f"      matched: {hit}")
            note = (
                f"{len(relevant)} open ticket(s) name a file this branch "
                f"changed. Address them in this branch, or judge them "
                f"irrelevant and merge."
            )
            if relevant_tickets_are_blocking:
                errors.append(note)
            else:
                # Warn only. Flip `relevant_tickets_are_blocking` to change it.
                print(f"  WARN: {note}")
                print("  (advisory only — this does not block the merge)")
        else:
            print("no open tickets name a file this branch changed")

    if errors:
        print(file=sys.stderr)
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1

    print("\nmerge-ready: ok")
    return 0


# ---------------------------------------------------------------------------
# Self-tests for the pure functions.
#
# Follows the check_lock_merge.py / check_sync_wowsims.py convention -- a
# tuple of small checks returning problem strings, not a pytest suite (this
# repo has no pytest infra). The pure halves are covered: `extract_ticket_paths`
# and `relevant_paths` take text and sets, so they need no branch, no repo
# state and no git. `check_gate_cli_on_a_scratch_repo` also runs the gate CLI
# on a throwaway repo.
#
#     python scripts/check_merge_ready.py --self-test
# ---------------------------------------------------------------------------


def check_extracts_common_paths() -> list[str]:
    text = (
        "The bug is in `packages/core/src/rank.ts` and its test\n"
        "packages/core/test/rank.test.ts. Repro: python scripts/foo.py\n"
    )
    got = extract_ticket_paths(text)
    want = {
        "packages/core/src/rank.ts",
        "packages/core/test/rank.test.ts",
        "scripts/foo.py",
    }
    return [] if got == want else [f"extract: got {sorted(got)}, want {sorted(want)}"]


def check_extracts_all_source_extensions() -> list[str]:
    text = "scripts/a.py scripts/b.mjs packages/c.tsx packages/d.go ui/e.js"
    got = extract_ticket_paths(text)
    if len(got) != 5:
        return [f"extensions: expected 5 paths, got {sorted(got)}"]
    return []


def check_ignores_prose_and_bare_filenames() -> list[str]:
    """A bare `rank.ts` is prose, not a path -- matching it would flag every
    ticket that merely discusses a file by name."""
    text = "The change to rank.ts broke sim.ts; see the report.md for detail."
    got = extract_ticket_paths(text)
    return [] if not got else [f"prose: expected no paths, got {sorted(got)}"]


def check_ignores_elided_paths() -> list[str]:
    """Ticket 156 writes `ui/.../upgrades_tab.tsx`; the `...` is prose."""
    got = extract_ticket_paths("see `ui/.../upgrades_tab.tsx` for the tab")
    return [] if not got else [f"elided: expected no paths, got {sorted(got)}"]


def check_ignores_nested_and_vendored_copies() -> list[str]:
    """A path under .scratch/ or vendor/ is not a file this repo can change,
    and must not match on its tail (`vendor/x/ui/core/sim.ts` -> ui/core/...).
    vendor/ is gitignored here, so it never appears in a diff anyway."""
    text = (
        ".scratch/set-bonus-value/loop/sim_meta.py\n"
        "vendor/tbc-new-fork/ui/core/sim.ts\n"
    )
    got = extract_ticket_paths(text)
    return [] if not got else [f"nested: expected no paths, got {sorted(got)}"]


def check_relevance_matches_only_on_overlap() -> list[str]:
    changed = {"packages/core/src/rank.ts", "scripts/assemble_universe.py"}
    hit = relevant_paths(changed, {"packages/core/src/rank.ts", "ui/core/sim.ts"})
    if hit != ["packages/core/src/rank.ts"]:
        return [f"relevance: expected the rank.ts hit, got {hit}"]
    miss = relevant_paths(changed, {"packages/core/src/view.ts"})
    if miss:
        return [f"relevance: expected no hit for an untouched file, got {miss}"]
    return []


def check_relevance_reports_every_matched_path() -> list[str]:
    """The report shows why a ticket matched, so all overlaps must come back,
    sorted -- not just the first."""
    changed = {"a/x.ts", "packages/core/src/rank.ts", "scripts/foo.py"}
    got = relevant_paths(changed, {"scripts/foo.py", "packages/core/src/rank.ts"})
    want = ["packages/core/src/rank.ts", "scripts/foo.py"]
    return [] if got == want else [f"matched: got {got}, want {want}"]


def check_relevance_normalizes_windows_separators() -> list[str]:
    """Tickets are handwritten; a backslash path must still match a diff."""
    got = relevant_paths({"packages/core/src/rank.ts"}, {"packages\\core\\src\\rank.ts"})
    return [] if got == ["packages/core/src/rank.ts"] else [f"winsep: got {got}"]


def check_extract_takes_dot_slash_prefix() -> list[str]:
    """`./scripts/x.py` and `/scripts/x.py` are the same file as `scripts/x.py`.

    The guard that rejects `.scratch/.../scripts/x.py` also rejected these two
    spellings, so a ticket writing either was silently invisible to the gate.
    """
    bad = []
    for text in ("./scripts/foo.py", "/scripts/foo.py", "scripts/foo.py"):
        got = extract_ticket_paths(text)
        if got != {"scripts/foo.py"}:
            bad.append(f"prefix: {text!r} gave {sorted(got)}")
    return bad


def check_extract_still_rejects_nested_copies() -> list[str]:
    """The `./` fix must not reopen the vendored/scratch tail-match hole."""
    bad = []
    for text in (
        ".scratch/wt-x/scripts/foo.py",
        "vendor/tbc-new-fork/ui/core/sim.ts",
    ):
        got = extract_ticket_paths(text)
        if got:
            bad.append(f"nested: {text!r} should match nothing, gave {sorted(got)}")
    return bad


def check_relevance_ignores_case() -> list[str]:
    """Windows and macOS filesystems are case-insensitive; matching must be too.

    The reported path is git's, not the ticket's, so the hit lines up with the
    diff a reader is about to look at.
    """
    got = relevant_paths({"packages/core/src/rank.ts"}, {"Packages/Core/Src/Rank.ts"})
    return [] if got == ["packages/core/src/rank.ts"] else [f"case: got {got}"]


def check_extract_skips_resolution_sections() -> list[str]:
    """Paths under a Resolution heading are where a fix landed, not open work.

    Every false positive measured on `feat/candidate-pool` (tickets 45, 156,
    214) came from one of these sections. Prose above the heading still counts.
    """
    text = (
        "Broken in packages/core/src/rank.ts\n"
        "## Resolution\n"
        "Fixed in scripts/already_done.py\n"
    )
    got = extract_ticket_paths(text)
    if got != {"packages/core/src/rank.ts"}:
        return [f"resolution: got {sorted(got)}"]
    if extract_ticket_paths("### Progress\nscripts/x.py"):
        return ["resolution: a Progress heading must close the ticket body too"]
    return []


def check_closed_section_does_not_swallow_the_rest() -> list[str]:
    """A closed section ends at the next same-or-higher heading, not at EOF.

    Ticket 156 opens `## Fixed along the way` at line 39 of 910 and keeps its
    unmet acceptance criteria below it. Cutting to end-of-file discarded the
    ticket's own live work -- silent under-reporting, the failure this file
    has been bitten by twice.
    """
    text = (
        "## Progress 2026-08-06\n"
        "landed in scripts/history.py\n"
        "### 2026-08-07 worker log\n"
        "also touched scripts/deeper.py\n"
        "## Acceptance criteria\n"
        "- [ ] fix packages/core/src/rank.ts\n"
    )
    got = extract_ticket_paths(text)
    if got != {"packages/core/src/rank.ts"}:
        return [f"section skip: got {sorted(got)}, want the acceptance path only"]
    return []


def check_comments_heading_stays_open() -> list[str]:
    """`## Comments` is a live decision log here, not a closing section.

    Ticket 212 records its chosen design and an acceptance decision under
    `## Comments`, so treating that heading as closed would hide open work.
    """
    got = extract_ticket_paths("## Comments\nplan: change packages/core/src/rank.ts\n")
    return [] if got == {"packages/core/src/rank.ts"} else [f"comments: got {sorted(got)}"]


def check_relevance_reports_every_case_variant() -> list[str]:
    """Two diff entries differing only by case must both be reported."""
    got = relevant_paths(
        {"packages/core/src/rank.ts", "packages/Core/src/rank.ts"},
        {"packages/core/src/rank.ts"},
    )
    want = ["packages/Core/src/rank.ts", "packages/core/src/rank.ts"]
    return [] if got == want else [f"case collision: got {got}, want {want}"]


def check_relevance_empty_sides_are_safe() -> list[str]:
    if relevant_paths(set(), {"packages/core/src/rank.ts"}):
        return ["empty diff must match nothing"]
    if relevant_paths({"packages/core/src/rank.ts"}, set()):
        return ["ticket with no paths must match nothing"]
    return []


def check_status_reads_from_text() -> list[str]:
    """Both Status forms must parse from text, same as from a path -- this is
    the bold-status bug (tickets 88/89, 147) reaching the new scan."""
    if read_status(path_text="**Status:** open\n\n# t") != "open":
        return ["read_status(path_text=) must parse the bold form"]
    if read_status(path_text="Status: claimed\n\n# t") != "claimed":
        return ["read_status(path_text=) must parse the plain form"]
    return []



def check_blocked_is_a_known_open_status() -> list[str]:
    """`blocked` must parse and must scan as open; unknown words must not.

    A ticket the gates cannot see cannot block anything (85, 88/89, 147), so
    `blocked` joins the open scans rather than hiding from them -- while the
    strictness that makes an unreadable status an error stays put.
    """
    if read_status(path_text="Status: blocked\n\n# t") != "blocked":
        return ["read_status must parse `Status: blocked`"]
    if "blocked" not in KNOWN_STATUSES:
        return ["`blocked` must be a known status"]
    if "blocked" not in OPEN_STATUSES:
        return ["`blocked` must scan as open -- it is a sub-state of open"]
    if "reopened?" in KNOWN_STATUSES:
        return ["unknown words must stay unknown"]
    return []


def check_bold_status_value_strips_to_a_known_word() -> list[str]:
    """A bold *value* (`Status: **blocked**`) must reach the membership tests
    stripped. `open_blockers_for_phase` read the raw group and would have
    silently dropped such a ticket from the phase gate (review F9)."""
    text = "Status: **blocked**\n\n# t"
    if read_status(path_text=text) != "blocked":
        return ["read_status must strip a bold status value"]
    raw = STATUS_RE.search(text)
    if raw is None:
        return ["STATUS_RE must match a bold status value"]
    if raw.group(1).lower().strip("*_`") not in OPEN_STATUSES:
        return ["a bold status value must survive the phase-gate test"]
    return []

_HEADER = "| ID | Axis | Disposition | Ticket / note |\n| --- | --- | --- | --- |\n"


def check_disposition_reads_every_section() -> list[str]:
    """Rows live in every `## Disposition` section, not just the first.

    Ticket 85: `re.search` read one section and skipped the rest, so a
    reviewer who appended a second table got a green gate over rows nobody
    checked.
    """
    text = (
        "## Disposition\n\n" + _HEADER + "| A1 | Adversarial | fixed | one |\n"
        "\n## Notes\n\n"
        "## Disposition\n\n" + _HEADER + "| A2 | Adversarial | wontfix | two |\n"
    )
    scan = scan_disposition(text)
    if scan.sections != 2:
        return [f"sections: got {scan.sections}, want 2"]
    ids = [r["id"] for r in scan.rows]
    return [] if ids == ["A1", "A2"] else [f"sections: got rows {ids}"]


def check_disposition_heading_with_trailing_text() -> list[str]:
    """`## Disposition (round 3)` is a Disposition section.

    The old anchor demanded a bare heading, so a round-numbered one matched
    nothing at all -- the whole table was invisible rather than merely
    unparsed.
    """
    text = "## Disposition (round 3)\n\n" + _HEADER + "| R3 | Domain | defer | t |\n"
    scan = scan_disposition(text)
    if scan.sections != 1:
        return [f"trailing heading: got {scan.sections} section(s), want 1"]
    ids = [r["id"] for r in scan.rows]
    return [] if ids == ["R3"] else [f"trailing heading: got rows {ids}"]


def check_single_typo_row_is_reported() -> list[str]:
    """One mistyped word among good rows is the silent case (ticket 381).

    `deferred` is the natural English spelling and does not match `defer`. It
    must parse as a row and then be named invalid -- not vanish.
    """
    text = (
        "## Disposition\n\n" + _HEADER + "| A1 | Adversarial | fixed | a |\n"
        "| A2 | Adversarial | deferred | b |\n"
        "| A3 | Domain | wontfix | c |\n"
    )
    scan = scan_disposition(text)
    if len(scan.rows) != 3:
        return [f"typo row: got {len(scan.rows)} rows, want all 3 parsed"]
    bad = [r["id"] for r in invalid_disposition_rows(scan.rows)]
    return [] if bad == ["A2"] else [f"typo row: invalid ids {bad}, want ['A2']"]


def check_all_typo_table_stays_loud() -> list[str]:
    """A wholly-broken table already failed loudly; it must keep doing so."""
    text = (
        "## Disposition\n\n" + _HEADER + "| A1 | Adversarial | nope | a |\n"
        "| A2 | Domain | nah | b |\n"
    )
    bad = [r["id"] for r in invalid_disposition_rows(scan_disposition(text).rows)]
    return [] if bad == ["A1", "A2"] else [f"all-typo: invalid ids {bad}"]


def check_five_column_table_is_counted_not_dropped() -> list[str]:
    """See scan_disposition's docstring."""
    text = (
        "## Disposition\n\n"
        "| ID | Axis | Sev | Finding | Disposition |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| A1 | Adversarial | low | a thing | fixed |\n"
        "| A2 | Domain | minor | another | wontfix |\n"
    )
    scan = scan_disposition(text)
    if scan.rows:
        return [f"5-column: got {len(scan.rows)} rows, want 0"]
    if scan.candidates != 2:
        return [f"5-column: got {scan.candidates} candidates, want 2"]
    lines = [n for n, _ in scan.unparsed]
    return [] if lines == [5, 6] else [f"5-column: unparsed lines {lines}, want [5, 6]"]


def check_escaped_pipe_in_note_parses() -> list[str]:
    """`\\|` inside a cell is content, not a column break. See `_CELL`."""
    text = (
        "## Disposition\n\n" + _HEADER
        + "| A1 | Adversarial | defer | `a \\| b` — .scratch/x/issues/1-z.md |\n"
    )
    rows = scan_disposition(text).rows
    if len(rows) != 1:
        return [f"escaped pipe: got {len(rows)} rows, want 1"]
    row = rows[0]
    if row["id"] != "A1" or row["disposition"] != "defer":
        return [f"escaped pipe: got {row['id']}/{row['disposition']}"]
    return [] if "\\|" in row["note"] else [f"escaped pipe: note lost it: {row['note']!r}"]


def check_header_and_separator_are_not_candidates() -> list[str]:
    """See `_is_header_or_separator`."""
    scan = scan_disposition("## Disposition\n\n" + _HEADER)
    if scan.candidates != 0:
        return [f"header/separator: got {scan.candidates} candidates, want 0"]
    if scan.header_rows != 1:
        return [f"header/separator: got {scan.header_rows} header rows, want 1"]
    return []


def check_crlf_input_parses() -> list[str]:
    """A review file with Windows endings must read identically.

    No tracked review file has CRLF today, but nothing stops one arriving,
    and `$` would otherwise strand a `\\r` in the last cell.
    """
    text = "## Disposition\n\n" + _HEADER + "| A1 | Adversarial | fixed | note |\n"
    if scan_disposition(text).rows != scan_disposition(text.replace("\n", "\r\n")).rows:
        return ["crlf: rows differ between LF and CRLF input"]
    return []


def check_empty_disposition_cell_is_invalid() -> list[str]:
    """A whitespace-only cell must never read as "no objection".

    The row pattern accepts whitespace, so stripping it to nothing has to
    land as invalid rather than as a quiet pass.
    """
    text = "## Disposition\n\n" + _HEADER + "| X1 | Axis |   | note |\n"
    scan = scan_disposition(text)
    if not scan.rows:
        return [] if scan.unparsed else ["empty cell: neither parsed nor reported"]
    bad = [r["id"] for r in invalid_disposition_rows(scan.rows)]
    return [] if bad == ["X1"] else [f"empty cell: accepted it; invalid ids {bad}"]


def check_no_finding_spellings_are_rejected() -> list[str]:
    """There is no fourth word.

    A Disposition row disposes of a finding; "this axis found nothing"
    disposes of nothing. All four spellings the corpus reached for must fail,
    so the row is not written at all.
    """
    problems = []
    for spelling in ("n/a", "—", "no finding", "no change needed"):
        text = "## Disposition\n\n" + _HEADER + f"| S1 | Spec | {spelling} | x |\n"
        rows = scan_disposition(text).rows
        if not rows:
            problems.append(f"no-finding: {spelling!r} did not parse as a row")
            continue
        if not invalid_disposition_rows(rows):
            problems.append(f"no-finding: {spelling!r} was accepted")
    return problems


def check_all_clean_review_is_distinguishable_from_no_table() -> list[str]:
    """"Every axis clean" and "the author forgot the table" are different.

    A header with no body rows is a legitimate all-clean review and must
    pass; a heading with no table at all must still fail. The header row is
    the only signal in the file separating the two.
    """
    clean = scan_disposition("## Disposition\n\n" + _HEADER)
    if (clean.sections, clean.header_rows, clean.rows, clean.unparsed) != (1, 1, [], []):
        return [
            f"all-clean: sections={clean.sections} header_rows={clean.header_rows} "
            f"rows={len(clean.rows)} unparsed={len(clean.unparsed)}"
        ]
    bare = scan_disposition("## Disposition\n\nsome prose, no table.\n")
    if bare.sections != 1 or bare.header_rows != 0:
        return [f"no-table: sections={bare.sections} header_rows={bare.header_rows}"]
    return []


def check_indented_row_is_not_silently_dropped() -> list[str]:
    """Markdown renders an indented table normally, so the gate must too.

    The row pattern demanded `^|` while the candidate walk allowed `^\\s*|`,
    so an indented row counted toward the denominator and reached neither
    `rows` nor `unparsed` — a `defer` with no ticket passed as `ok`. Found by
    the adversarial axis of this branch's own review.
    """
    problems = []
    for label, raw in (
        ("indented", "   | A1 | Adversarial | defer | no ticket |"),
        ("trailing", "| A1 | Adversarial | defer | no ticket |   "),
    ):
        scan = scan_disposition("## Disposition\n\n" + _HEADER + raw + "\n")
        if len(scan.rows) != 1:
            problems.append(
                f"{label}: got {len(scan.rows)} rows and "
                f"{len(scan.unparsed)} unparsed, want the row parsed"
            )
    return problems


def check_every_candidate_reaches_one_list() -> list[str]:
    """No row-shaped line may fall between `rows` and `unparsed`.

    The invariant that makes the denominator trustworthy: a line counted as a
    candidate is either parsed or reported. A line in neither is invisible
    while the count still claims to have seen it.
    """
    text = (
        "## Disposition\n\n" + _HEADER
        + "| A1 | Adversarial | fixed | fine |\n"
        "   | A2 | Adversarial | defer | indented |\n"
        "| - | - | - | - | - |\n"
        "| A3 | Domain | nope | bad word |\n"
        "| B1 | Spec | x | y | five columns |\n"
    )
    scan = scan_disposition(text)
    leaked = scan.candidates - len(scan.rows) - len(scan.unparsed)
    if leaked:
        return [
            f"leak: {scan.candidates} candidates, {len(scan.rows)} parsed, "
            f"{len(scan.unparsed)} unparsed — {leaked} unaccounted"
        ]
    return []


def check_duplicate_unparsed_lines_get_distinct_numbers() -> list[str]:
    """Two identical unreadable rows must not both report the first one.

    `str.index` on the matched text collapses them; the walk is positional to
    avoid exactly this. Nothing covered it until the adversarial axis said so.
    """
    dup = "| Z1 | Adv | sev | bad | extra |"
    text = (
        "## Disposition\n\n" + _HEADER + dup + "\n"
        "| A1 | Adversarial | fixed | pad |\n" + dup + "\n"
    )
    lines = [n for n, _ in scan_disposition(text).unparsed]
    return [] if lines == [5, 7] else [f"duplicate unparsed: lines {lines}, want [5, 7]"]


def _with_linked_ticket(run):
    """Call `run(carry)` with ROOT and CARRY pointed at a throwaway tree whose
    issues directory holds `1-open.md` and `9-link.md`, a link to it."""
    import tempfile

    global ROOT, CARRY
    saved = ROOT, CARRY
    with tempfile.TemporaryDirectory() as tmp:
        ROOT = Path(tmp)
        CARRY = ROOT / CARRY_REL
        try:
            CARRY.mkdir(parents=True)
            (CARRY / "1-open.md").write_text("Status: open\n\n# t\n")
            (CARRY / "9-link.md").symlink_to("1-open.md")
            return run(CARRY)
        finally:
            ROOT, CARRY = saved


def check_defer_refuses_a_linked_ticket() -> list[str]:
    """A `defer` row naming a link is refused as a missing ticket (F3-1): a
    link is not a ticket (`is_ticket_file`)."""
    import contextlib
    import io

    def run(carry: Path) -> list[str]:
        review = carry.parent / "review.md"
        rel = (carry / "9-link.md").relative_to(ROOT).as_posix()
        review.write_text(
            "## Disposition\n\n" + _HEADER + f"| A1 | Adv | defer | `{rel}` |\n"
        )
        with contextlib.redirect_stdout(io.StringIO()):
            errors = review_file_errors(review)
        want = f"A1: defer ticket missing: {rel}"
        return [] if errors == [want] else [f"defer to a link: {errors}, want [{want!r}]"]
    return _with_linked_ticket(run)


def check_open_list_skips_linked_tickets() -> list[str]:
    """`pnpm issues:open` does not list a link as a second ticket (F3-2)."""
    def run(carry: Path) -> list[str]:
        names = [p.name for p, *_ in list_open_carry_forward()]
        return [] if names == ["1-open.md"] else [f"open list: {names}, want ['1-open.md']"]
    return _with_linked_ticket(run)


def check_closing_without_verified_by_is_flagged() -> list[str]:
    """A ticket flipped to closed on the branch needs a `Verified by:` line
    after its Status line (docs/agents/issue-tracker.md)."""
    old = "Status: open\nType: bug\n\n# t\n"
    bare = "Status: closed\nType: bug\n\n# t\n"
    verified = "Status: closed\nVerified by: `git log -1 abc1234`\nType: bug\n\n# t\n"
    problems = []
    if not closed_without_verification(old, bare):
        problems.append("open -> closed with no Verified by: line must be flagged")
    if closed_without_verification(old, verified):
        problems.append("open -> closed with a Verified by: line must pass")
    return problems


def check_closing_rule_edges() -> list[str]:
    """Which flips count, and what counts as a `Verified by:` line."""
    open_t = "Status: open\n\n# t\n"
    cases = [
        # (old, new, want flagged, label)
        (None, "Status: closed\n\n# t\n", True, "a ticket added closed"),
        (open_t, "Status: resolved\n\n# t\n", True, "open -> resolved"),
        (open_t, "Status: wontfix\n\n# t\n", False, "open -> wontfix"),
        ("Status: closed\n\n# t\n", "Status: closed\n\n# t\nedit\n", False,
         "a ticket already closed at the base"),
        (open_t, "Verified by: x\nStatus: closed\n\n# t\n", True,
         "Verified by: above the Status line"),
        (open_t, "Status: closed\n\n# t\n\nVerified by:\n", True,
         "an empty Verified by: at the end of the file"),
        (open_t, "Status: closed\nVerified by:   \n\n# t\n", True,
         "a Verified by: line holding only spaces, then a blank line"),
        (open_t, "Status: closed\n\n## Closed\n\nVerified by:\n`pnpm verify` -> 0\n",
         False, "a Verified by: whose value is on the next line"),
        (open_t, "Status: closed\n\nVerified by:\n\n```\nls x\n```\n", False,
         "a Verified by: with a blank line before its code block (ticket 409)"),
        (open_t, "**Status:** closed\n**Verified by:** `abc1234`\n", False,
         "the bold form"),
        (open_t, "**Status:** closed\n**Verified by:**\n\n# t\n", True,
         "an empty bold Verified by:"),
        (open_t, "Status: closed\nVerified by:\nType: bug\n", True,
         "an empty Verified by: directly above a header line"),
        (open_t, "Status: closed\r\nVerified by:\r\nType: bug\r\n", True,
         "an empty Verified by: above a header line, CRLF"),
        (open_t, "**Status:** closed\n**Verified by:**\n**Type:** bug\n", True,
         "an empty bold Verified by: above a bold header line"),
        # Ticket 624 R1: any line in the header block is a header, whatever
        # its key -- tickets use keys no fixed list kept up with.
        (open_t, "Status: closed\nVerified by:\nSeverity: major\n", True,
         "an empty Verified by: above Severity: (624 R1)"),
        (open_t, "Status: closed\nVerified by:\nBranch: feat/x\n\n# t\n", True,
         "an empty Verified by: above Branch: (624 R1)"),
        (open_t, "Status: closed\nVerified by:\nProgress: 3 of 4 done\n", True,
         "an empty Verified by: above Progress: (624 R1)"),
        (open_t, "Status: closed\nVerified by:\nNote: see the review\n", True,
         "an empty Verified by: above Note: (624 R1)"),
        # Ticket 624 R2: a value counts only when it names evidence in one of
        # the three forms (docs/agents/issue-tracker.md, "Closing a ticket").
        (open_t, "Status: closed\n\nVerified by:\n\n```\n```\n", True,
         "an empty code block (624 R2)"),
        (open_t, "Status: closed\n\nVerified by:\n\n```sh\n\n```\n", True,
         "a code block holding only a blank line (624 R2)"),
        (open_t, "Status: closed\n\nVerified by:\n\n```\nTODO\n```\n", True,
         "a code block holding only TODO (624 R2)"),
        (open_t, "Status: closed\nVerified by: ---\n", True, "a lone --- (624 R2)"),
        (open_t, "Status: closed\nVerified by: —\n", True, "a lone em dash (624 R2)"),
        (open_t, "Status: closed\nVerified by: (none)\n", True, "(none) (624 R2)"),
        (open_t, "Status: closed\nVerified by: `(none)`\n", True,
         "(none) in backticks (624 R2)"),
        # Ticket 624 R3: below the header block, a `Key:` line or a line that
        # starts with `#` but is no heading can be the value.
        (open_t, "Status: closed\n\nVerified by:\n#409's command `ls x` -> 0\n", False,
         "a value line starting with # that is no heading (624 R3)"),
        (open_t, "Status: closed\n\nVerified by:\nVerified: `pnpm verify` -> 0\n", False,
         "a value line starting with Verified: (624 R3)"),
        (open_t, "Status: closed\n\nVerified by:\nResolution: tbc-gear-prio@abc1234\n",
         False, "a value line starting with Resolution: (624 R3)"),
        (open_t, "Status: closed\n\nVerified by:\n#### Notes\n`ls x`\n", True,
         "a heading below an empty label ends it"),
        (open_t, "Status: closed\nVerified by: TODO\n", True, "a TODO placeholder"),
        (open_t, "Status: closed\nVerified by: n/a\n", True, "an n/a placeholder"),
        (open_t, "Status: closed\nVerified by: `none`\n", True, "a none placeholder"),
        (open_t, "Status: closed\nVerified by:\nType: bug\n\nVerified by: `abc1234`\n",
         False, "an empty label, then a filled one further down"),
        # Prose alone names none of the three forms (ticket 624); whether a
        # value in one of them is real evidence is the reviewer's call.
        (open_t, "Status: closed\nVerified by:\n\nThe tab rendered it.\n", True,
         "prose below the label, with no command, repo@sha or review file"),
        (open_t, "Status: closed\nVerified by: owner, on tbc-new-fork@316326a95\n",
         False, "<repo>@<sha> in prose"),
        (open_t, "Status: closed\nVerified by: review docs/reviews/feat-x.md\n",
         False, "a docs/reviews/ path in prose"),
        (open_t, "Status: closed\n\nVerified by: owner observation; string read\n"
         "at `vendor/x/translation.json:893`.\n", False,
         "a command on the line after a filled label (ticket 330)"),
        (open_t, "Status: closed\n\nVerified by: owner observation\n\n`ls x`\n", True,
         "a command after a blank line below a filled label is not its value"),
    ]
    problems = []
    for old, new, want, label in cases:
        if closed_without_verification(old, new) != want:
            problems.append(f"{label}: flagged should be {want}")
    return problems


def check_closing_rule_reads_git() -> list[str]:
    """The git side of the closing rule, on a throwaway repo: committed,
    uncommitted and untracked closes are judged; a subfolder is ignored; and
    `--branch X` from another checkout reads X's tip, not the working tree."""
    import tempfile

    bare = "Status: closed\n\n# t\n"
    good = "Status: closed\nVerified by: `pnpm verify`\n\n# t\n"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        hooks = root / "no-hooks"
        hooks.mkdir()

        def git(*argv: str) -> None:
            subprocess.run(
                ["git", "-c", f"core.hooksPath={hooks.as_posix()}",
                 "-c", "user.name=t", "-c", "user.email=t@t",
                 "-c", "commit.gpgsign=false", *argv],
                cwd=root, check=True, capture_output=True,
            )

        def put(name: str, text: str) -> None:
            p = root / CARRY_REL / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8", newline="")

        try:
            git("init", "-q", "-b", INTEGRATION_BRANCH)
            for name in ("1-a.md", "2-b.md", "4-d.md", "sub/5-e.md"):
                put(name, "Status: open\n\n# t\n")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            git("checkout", "-q", "-b", "feat")
            put("1-a.md", bare)
            put("4-d.md", good)
            put("sub/5-e.md", bare)
            git("add", "-A")
            git("commit", "-q", "-m", "close")
            put("2-b.md", "Status: closed\r\nVerified by:\r\nType: bug\r\n")
            put("3-c.md", bare)
        except (OSError, subprocess.CalledProcessError) as exc:
            return [f"closing rule git test could not build its repo: {exc}"]

        want = [f"{CARRY_REL}/{n}" for n in ("1-a.md", "2-b.md", "3-c.md")]
        problems = []
        changes, why = read_changes("feat", root=root)
        got = tickets_closed_without_verification(changes) if changes else why
        if got != want:
            problems.append(f"working tree: got {got}, want {want}")
        git("add", "-A")
        git("commit", "-q", "-m", "rest")
        git("checkout", "-q", INTEGRATION_BRANCH)
        changes, why = read_changes("feat", root=root)
        got = tickets_closed_without_verification(changes) if changes else why
        if got != want:
            problems.append(f"--branch from another checkout: got {got}, want {want}")
        return problems


def _scratch_git(root: Path):
    """A `git` runner for a throwaway repo at `root`, with no hooks and a
    fixed identity, so a test never runs this repo's pre-commit."""
    hooks = root / "no-hooks"
    hooks.mkdir()

    def git(*argv: str) -> None:
        subprocess.run(
            ["git", "-c", f"core.hooksPath={hooks.as_posix()}",
             "-c", "user.name=t", "-c", "user.email=t@t",
             "-c", "commit.gpgsign=false", *argv],
            cwd=root, check=True, capture_output=True,
        )

    return git


def _scratch_branch(root: Path, git, name: str, writes: dict, deletes=()) -> None:
    """Make branch `name` off dev with the given file writes and deletions."""
    git("checkout", "-q", INTEGRATION_BRANCH)
    git("checkout", "-q", "-b", name)
    for rel in deletes:
        git("rm", "-q", rel)
    for rel, text in writes.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="")
    git("add", "-A")
    git("commit", "-q", "-m", name)


_OWN_REVIEW = "docs/reviews/chore-x.md"


def check_review_requirement_by_changed_files() -> list[str]:
    """Which changed-file sets need a review file. None means required."""
    cases = [
        ("tooling only", {".claude/skills/a/SKILL.md", "AGENTS.md"}, None, False),
        ("tooling and its own review", {"docs/agents/x.md", _OWN_REVIEW}, None, False),
        ("tooling and its tickets",
         {".claude/agents/g.md", ".scratch/carry-forward/issues/9-t.md",
          ".scratch/carry-forward/map.md"}, None, False),
        ("hooks and harness config",
         {".claude/hooks/h.py", ".claude/settings.json", ".claude/launch.json"},
         None, False),
        ("mixed", {"AGENTS.md", "packages/core/src/rank.ts"}, None, True),
        ("another branch's review", {"AGENTS.md", "docs/reviews/feat-y.md"}, None, True),
        ("gate script", {"AGENTS.md", "scripts/check_merge_ready.py"}, None, True),
        ("other doc", {"docs/stage0-findings.md"}, None, True),
        ("a prefix that is not a folder", {"AGENTS.md.bak"}, None, True),
        ("carry-forward notes and plans are tooling",
         {".scratch/carry-forward/notes/n.md", ".scratch/carry-forward/plans/p.md"},
         None, False),
        ("nothing changed", set(), None, True),
        ("changed files unknown", {"AGENTS.md"}, "no merge base", True),
    ]
    problems = []
    for name, changed, why, want_required in cases:
        got_required = review_exemption_reason(changed, why, _OWN_REVIEW) is None
        if got_required != want_required:
            problems.append(
                f"review requirement, {name}: required={got_required}, want {want_required}"
            )
    got = product_files(
        {"AGENTS.md", _OWN_REVIEW, "packages/core/src/rank.ts", "scripts/merge_to_dev.py"},
        _OWN_REVIEW,
    )
    want = ["packages/core/src/rank.ts", "scripts/merge_to_dev.py"]
    if got != want:
        problems.append(f"product files of a mixed branch: got {got}, want {want}")
    ticket = ".scratch/carry-forward/issues/9-t.md"
    got = product_files({"AGENTS.md", ticket}, _OWN_REVIEW, {ticket})
    if got != [ticket]:
        problems.append(f"a deleted open ticket is not a product file: got {got}")
    if review_exemption_reason({"AGENTS.md", ticket}, None, _OWN_REVIEW, {ticket}):
        problems.append("a branch deleting an open ticket needs no review file")
    return problems


def check_ticket_needs_review_rule() -> list[str]:
    """Which changes to a ticket at the merge base need the review file."""
    blocker = "Status: open\nBlocks: phase-9, phase-10\n\n# t\n"
    cases = [
        ("open ticket deleted", blocker, None, True),
        ("open to wontfix", blocker, blocker.replace("open", "wontfix"), True),
        ("open to closed with no Verified by:", blocker,
         blocker.replace("open", "closed"), True),
        ("bold open to resolved with no Verified by:", "**Status:** open\n\n# t\n",
         "**Status:** resolved\n\n# t\n", True),
        ("open to closed with a placeholder Verified by:", blocker,
         blocker.replace("open", "closed\nVerified by: TODO"), True),
        ("open to closed, verified", blocker,
         blocker.replace("open", "closed\nVerified by: `pnpm verify`"), False),
        ("bold open to resolved, verified", "**Status:** open\n\n# t\n",
         "**Status:** resolved\nVerified by: `true`\n\n# t\n", False),
        ("verified close that also drops its Blocks:", blocker,
         "Status: closed\nVerified by: `true`\n\n# t\n", False),
        ("open to an unknown status", blocker, blocker.replace("open", "done"), True),
        ("Blocks: line removed", blocker, "Status: open\n\n# t\n", True),
        ("Blocks: value removed", blocker, blocker.replace(", phase-10", ""), True),
        ("Blocks: value changed", blocker, blocker.replace("phase-9", "phase-11"), True),
        ("Blocks: values reordered", blocker,
         blocker.replace("phase-9, phase-10", "phase-10, phase-9"), False),
        ("body edited", blocker, blocker + "more notes\n", False),
        ("open to claimed", blocker, blocker.replace("open", "claimed"), False),
        ("Blocks: line added", "Status: open\n\n# t\n",
         "Status: open\nBlocks: phase-9\n\n# t\n", False),
        ("no status at the base counts as open", "# t\n", None, True),
        ("wontfix ticket deleted", "Status: wontfix\n\n# t\n", None, False),
        ("closed ticket deleted", "Status: closed\n\n# t\n", None, False),
        ("wontfix ticket loses its Blocks:", "Status: wontfix\nBlocks: phase-9\n",
         "Status: wontfix\n", False),
    ]
    return [
        f"ticket needs review, {name}: got {not want}, want {want}"
        for name, old, new, want in cases
        if ticket_needs_review(old, new) != want
    ]


def check_gate_paths_win_over_tooling_paths() -> list[str]:
    """Adding `scripts/` to TOOLING_PATHS still leaves the gate's own code
    needing the product review."""
    widened = TOOLING_PATHS + ("scripts/", ".githooks/")
    problems = [
        f"gate path {p} counted as tooling"
        for p in ("scripts/check_merge_ready.py", "scripts/merge_to_dev.py",
                  "scripts/run_verify.mjs", ".githooks/pre-commit")
        if is_tooling_path(p, widened)
    ]
    if not is_tooling_path("scripts/other.py", widened):
        problems.append("widened list not applied to a non-gate script")
    return problems


def check_review_requirement_reads_git() -> list[str]:
    """On a throwaway repo: a tooling-only branch needs no review file, and a
    mixed branch and a branch that moves product code into a tooling path
    both do. The move is listed under both names: with rename detection on,
    git lists only the new one, and the product file would be missed."""
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        git = _scratch_git(root)
        try:
            git("init", "-q", "-b", INTEGRATION_BRANCH)
            (root / "packages").mkdir()
            (root / "packages" / "x.ts").write_text("export const x = 1;\n" * 20)
            (root / "AGENTS.md").write_text("# rules\n")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            _scratch_branch(root, git, "tooling", {
                "AGENTS.md": "# rules\nnew rule\n",
                ".claude/skills/s/SKILL.md": "skill\n",
                _OWN_REVIEW: "review\n",
            })
            _scratch_branch(root, git, "mixed", {
                "AGENTS.md": "# rules\nnew rule\n",
                "packages/x.ts": "export const x = 2;\n",
            })
            _scratch_branch(root, git, "move", {
                "docs/agents/x.ts": "export const x = 1;\n" * 20,
            }, deletes=("packages/x.ts",))
        except (OSError, subprocess.CalledProcessError) as exc:
            return [f"review requirement git test could not build its repo: {exc}"]
        problems = []
        changes, why = read_changes("move", root=root)
        got = set(changes.names) if changes else set()
        want = {"packages/x.ts", "docs/agents/x.ts"}
        if why or got != want:
            problems.append(f"rename: got {sorted(got)} ({why}), want {sorted(want)}")
        for branch, want_required in (("tooling", False), ("mixed", True), ("move", True)):
            changes, why = read_changes(branch, root=root)
            changed = set(changes.names) if changes else set()
            got_required = review_exemption_reason(changed, why, _OWN_REVIEW) is None
            if got_required != want_required:
                problems.append(
                    f"branch {branch}: required={got_required}, want {want_required} "
                    f"(changed {sorted(changed)}, {why})"
                )
        return problems


def _run_gate_copy(root: Path, *argv: str) -> tuple[int, str, str]:
    """Run the copy of this file at `root/scripts/` as a CLI; (rc, stdout, stderr)."""
    # No bytecode: a scripts/__pycache__/ from the gate_copy import would be
    # an untracked change in the scratch repo.
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    out = subprocess.run(
        [sys.executable, str(root / "scripts" / Path(__file__).name), *argv],
        cwd=root, capture_output=True, text=True, env=env,
    )
    return out.returncode, out.stdout, out.stderr


def check_gate_cli_on_a_scratch_repo() -> list[str]:
    """End to end, through `main()` and `check()`: a copy of this file runs as
    the CLI in a throwaway repo, so the "review not required" decision and the
    `--product-files` output are tested where they are made, not only in the
    pure helpers they call."""
    import shutil
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        git = _scratch_git(root)
        try:
            git("init", "-q", "-b", INTEGRATION_BRANCH)
            (root / "scripts").mkdir()
            shutil.copy(Path(__file__), root / "scripts" / Path(__file__).name)
            shutil.copy(Path(__file__).with_name("gate_copy.py"), root / "scripts" / "gate_copy.py")
            (root / "packages").mkdir()
            (root / "packages" / "x.ts").write_text("export const x = 1;\n")
            (root / "AGENTS.md").write_text("# rules\n")
            carry = root / CARRY_REL
            carry.mkdir(parents=True)
            (carry / "1-open.md").write_text("Status: open\nBlocks: phase-9\n\n# t\n")
            (carry / "2-closed.md").write_text(
                "Status: closed\nVerified by: `pnpm verify`\n\n# t\n"
            )
            (carry / "7-wontfix.md").write_text("Status: wontfix\n\n# t\n")
            (carry / "3-two.md").write_text(
                "Status: open\nBlocks: phase-11\nBlocks: phase-12\n\n# t\n"
            )
            # Not a ticket: every ticket scan reads top-level files only.
            (carry / "archive").mkdir()
            (carry / "archive" / "5-old.md").write_text("Status: open\n\n# t\n")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            _scratch_branch(root, git, "tooling", {
                "AGENTS.md": "# rules\nnew rule\n",
                ".claude/skills/s/SKILL.md": "skill\n",
            })
            _scratch_branch(root, git, "mixed", {
                "AGENTS.md": "# rules\nnew rule\n",
                "packages/x.ts": "export const x = 2;\n",
            })
            open_rel = f"{CARRY_REL}/1-open.md"
            closed_rel = f"{CARRY_REL}/2-closed.md"
            for name, rel in (("drop-open", open_rel), ("phase-9/drop", open_rel),
                              ("drop-closed", closed_rel),
                              ("drop-wontfix", f"{CARRY_REL}/7-wontfix.md"),
                              ("drop-nested", f"{CARRY_REL}/archive/5-old.md")):
                _scratch_branch(root, git, name, {"AGENTS.md": "# rules\nx\n"},
                                deletes=(rel,))
            for name, text in (
                ("edit-open", "Status: open\nBlocks: phase-9\n\n# t\nmore notes\n"),
                ("phase-9/wontfix", "Status: wontfix\nBlocks: phase-9\n\n# t\n"),
                ("wontfix", "Status: wontfix\nBlocks: phase-9\n\n# t\n"),
                ("phase-9/unblock", "Status: open\n\n# t\n"),
                ("reblock", "Status: open\nBlocks: phase-10\n\n# t\n"),
                ("close-open", "Status: closed\nVerified by: `true`\nBlocks: phase-9\n\n# t\n"),
                ("phase-9/close-true", "Status: closed\nVerified by: `true`\n\n# t\n"),
                ("phase-9/close-bare", "Status: closed\nBlocks: phase-9\n\n# t\n"),
                ("phase-9/blank-blocks", "Status: open\nBlocks: ,\nBlocks: phase-9\n\n# t\n"),
            ):
                _scratch_branch(root, git, name, {open_rel: text})
            _scratch_branch(root, git, "phase-11/swap", {
                f"{CARRY_REL}/3-two.md":
                    "Status: open\nBlocks: phase-12\nBlocks: phase-11\n\n# t\n",
            })

            def link_branch(name: str, rel: str, target: str) -> None:
                git("checkout", "-q", INTEGRATION_BRANCH)
                git("checkout", "-q", "-b", name)
                (root / rel).unlink(missing_ok=True)
                (root / rel).symlink_to(target)
                git("add", "-A")
                git("commit", "-q", "-m", name)

            link_branch("phase-9/symlink", open_rel, "2-closed.md")
            # A link's text in git is its target, which can read as a ticket.
            link_branch("link-text", open_rel, "Status: closed\nVerified by: `true`\n")
            link_branch("phase-9/link-copy", f"{CARRY_REL}/9-link.md", "1-open.md")
            git("branch", "empty", INTEGRATION_BRANCH)
            git("checkout", "-q", INTEGRATION_BRANCH)
        except (OSError, subprocess.CalledProcessError) as exc:
            return [f"gate CLI test could not build its repo: {exc}"]

        problems = []
        # (branch, gate rc, text the gate prints, --product-files rc, its stdout)
        cases = (
            ("tooling", 0, "review not required", 0, ""),
            ("mixed", 1, "missing review", 0, "packages/x.ts\n"),
            # Deleting an open ticket drops it from every ticket check, and a
            # phase blocker with it, so the deletion needs the product review.
            ("drop-open", 1, "missing review", 0, f"{open_rel}\n"),
            ("phase-9/drop", 1, "missing review", 0, f"{open_rel}\n"),
            ("drop-closed", 0, "review not required", 0, ""),
            ("drop-wontfix", 0, "review not required", 0, ""),
            ("drop-nested", 0, "review not required", 0, ""),
            # The ticket rule (`ticket_needs_review`) through the CLI.
            ("edit-open", 0, "review not required", 0, ""),
            ("phase-9/wontfix", 1, "missing review", 0, f"{open_rel}\n"),
            ("wontfix", 1, "missing review", 0, f"{open_rel}\n"),
            ("phase-9/unblock", 1, "missing review", 0, f"{open_rel}\n"),
            ("reblock", 1, "missing review", 0, f"{open_rel}\n"),
            ("close-open", 0, "review not required", 0, ""),
            ("phase-9/close-true", 0, "review not required", 0, ""),
            ("phase-9/close-bare", 1, "missing review", 0, f"{open_rel}\n"),
            # Moving a ticket's values between `Blocks:` lines changes nothing:
            # the phase scan reads every line, as the ticket rule does.
            ("phase-9/blank-blocks", 1, "open Blocks: phase-9", 0, ""),
            ("phase-11/swap", 1, "open Blocks: phase-11", 0, ""),
            # A symlink is not a ticket: an open ticket replaced by a link is
            # deleted, and a link to a ticket is not a second copy of it.
            ("phase-9/symlink", 1, "missing review", 0, f"{open_rel}\n"),
            ("link-text", 1, "missing review", 0, f"{open_rel}\n"),
            ("phase-9/link-copy", 1, "1 open Blocks: phase-9", 0, ""),
            # No changed file is not "every changed file is tooling": the gate
            # requires the review, so --product-files must not say to skip it.
            ("empty", 1, "missing review", 1, ""),
        )
        def put_stubs(text: str):
            def put() -> None:
                for rel in (".bashrc", ".claude/settings.local.json"):
                    (root / rel).write_text(text)
            return put

        # (name, working-tree change on the checked-out `tooling` branch, gate
        # rc, text, --product-files stdout): what `--check-only` previews must
        # match what the gate says once the change is committed.
        uncommitted = (
            ("uncommitted ticket deletion", lambda: (carry / "1-open.md").unlink(),
             1, "missing review", f"{open_rel}\n"),
            ("uncommitted wontfix",
             lambda: (carry / "1-open.md").write_text("Status: wontfix\n\n# t\n"),
             1, "missing review", f"{open_rel}\n"),
            ("uncommitted product edit",
             lambda: (root / "packages" / "x.ts").write_text("export const x = 3;\n"),
             1, "missing review", "packages/x.ts\n"),
            ("untracked product file",
             lambda: (root / "packages" / "new.ts").write_text("export const y = 1;\n"),
             1, "missing review", "packages/new.ts\n"),
            # The empty files the agent sandbox leaves in a checkout
            # (`holds_no_work`) are no work; the same path with content is.
            ("empty sandbox stubs", put_stubs(""), 0, "review not required", ""),
            ("sandbox stub path with content", put_stubs("x"),
             1, "missing review", ".bashrc\n.claude/settings.local.json\n"),
        )
        def stage_then_undo(rel: str, staged: str):
            def change() -> None:
                path = root / rel
                kept = path.read_text()
                path.write_text(staged)
                git("add", rel)
                path.write_text(kept)
            return change

        # (name, change): the staged copy of a file differs from its working
        # copy, so the gate cannot tell which one a commit takes and refuses.
        partly_staged = (
            ("partly staged ticket",
             stage_then_undo(open_rel, "Status: wontfix\nBlocks: phase-9\n\n# t\n")),
            ("partly staged product file",
             stage_then_undo("packages/x.ts", "export const x = 4;\n")),
        )
        def hide_wontfix(flag: str):
            def change() -> None:
                git("update-index", flag, open_rel)
                (carry / "1-open.md").write_text("Status: open\nBlocks: phase-9\n\n# t\n")
            return change

        # (name, change) on the checked-out `wontfix` branch: git hides the
        # working copy's difference from the commit, so the gate refuses.
        hidden = (
            ("skip-worktree ticket", hide_wontfix("--skip-worktree")),
            ("assume-unchanged ticket", hide_wontfix("--assume-unchanged")),
        )
        # (branch, gate rc, text, --product-files stdout), run with `dev`
        # checked out: the gate must read each branch's tip, not the working
        # tree, which holds dev's copy of every file.
        from_another_checkout = (
            ("phase-9/wontfix", 1, "missing review", f"{open_rel}\n"),
            ("phase-9/symlink", 1, "missing review", f"{open_rel}\n"),
            ("link-text", 1, "missing review", f"{open_rel}\n"),
            ("mixed", 1, "missing review", "packages/x.ts\n"),
            ("tooling", 0, "review not required", ""),
        )

        def expect(label: str, branch: str, want_rc: int, want_text: str,
                   want_pf_rc: int, want_pf: str) -> None:
            rc, out, err = _run_gate_copy(root, "--branch", branch)
            if rc != want_rc or want_text not in out + err:
                problems.append(
                    f"gate on {label} with no review file: rc={rc}, want {want_rc} "
                    f"and {want_text!r}; output {(out + err)[-300:]!r}"
                )
            rc, out, err = _run_gate_copy(root, "--product-files", "--branch", branch)
            if rc != want_pf_rc or out != want_pf:
                problems.append(
                    f"--product-files on {label}: rc={rc} stdout={out!r}, "
                    f"want rc={want_pf_rc} stdout={want_pf!r} (stderr {err[-200:]!r})"
                )
            if branch == "empty" and "no file changed" not in err:
                problems.append(f"--product-files on empty: stderr {err!r}")

        for branch, want_rc, want_text, want_pf_rc, want_pf in cases:
            # The gate reads tickets and the review file from the working
            # tree, as it does when a branch's author runs it.
            git("checkout", "-q", branch)
            expect(branch, branch, want_rc, want_text, want_pf_rc, want_pf)
        for label, change, want_rc, want_text, want_pf in uncommitted:
            git("checkout", "-q", "-f", "tooling")
            change()
            expect(label, "tooling", want_rc, want_text, 0, want_pf)
            git("checkout", "-q", "-f", "tooling")
            git("clean", "-fdq", "-e", "no-hooks")
        for label, change in partly_staged:
            git("checkout", "-q", "-f", "tooling")
            change()
            expect(label, "tooling", 1, "staged copy differs", 1, "")
            git("checkout", "-q", "-f", "tooling")
        for label, change in hidden:
            git("checkout", "-q", "-f", "wontfix")
            change()
            expect(label, "wontfix", 1, "git is set to ignore", 1, "")
            git("update-index", "--no-skip-worktree", open_rel)
            git("update-index", "--no-assume-unchanged", open_rel)
            git("checkout", "-q", "-f", "wontfix")
        git("checkout", "-q", INTEGRATION_BRANCH)
        for branch, want_rc, want_text, want_pf in from_another_checkout:
            expect(f"{branch} from {INTEGRATION_BRANCH}", branch, want_rc, want_text, 0, want_pf)
        return problems


def check_ticket_number_clash_rule() -> list[str]:
    """Ticket 834: only a ticket the branch adds can clash, and only with a
    different file of the same number in the merge result."""
    cases = (
        ("number dev already has", {"8-b.md"}, {"8-a.md", "8-b.md", "9-c.md"}, ["8-b.md"]),
        ("new number", {"10-d.md"}, {"8-a.md", "10-d.md"}, []),
        ("old duplicates the branch did not add", {"10-d.md"}, {"5-a.md", "5-b.md", "10-d.md"}, []),
        ("two added files with one number", {"11-a.md", "11-b.md"}, {"11-a.md", "11-b.md"},
         ["11-a.md", "11-b.md"]),
        ("leading zero", {"08-b.md"}, {"8-a.md", "08-b.md"}, ["08-b.md"]),
        ("not numbered", {"NEXT", "notes.md"}, {"NEXT", "notes.md", "1-a.md"}, []),
    )
    problems = []
    for label, added, merged, want in cases:
        got = sorted(name for name, _ in ticket_number_clashes(added, merged))
        if got != want:
            problems.append(f"ticket number clash, {label}: got {got}, want {want}")
    return problems


def check_ticket_number_gate_on_a_scratch_repo() -> list[str]:
    """Ticket 834, through the CLI: dev already holds a duplicate pair (as
    832 records on the real dev) and files 8 after the branches fork. Only a
    branch that adds a number the merge result already has fails."""
    import shutil
    import tempfile

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        git = _scratch_git(root)
        try:
            git("init", "-q", "-b", INTEGRATION_BRANCH)
            (root / "scripts").mkdir()
            shutil.copy(Path(__file__), root / "scripts" / Path(__file__).name)
            shutil.copy(Path(__file__).with_name("gate_copy.py"), root / "scripts" / "gate_copy.py")
            carry = root / CARRY_REL
            carry.mkdir(parents=True)
            (carry / "5-a.md").write_text("Status: open\n\n# t\n")
            # Closed, so the branch that renumbers it needs no review file.
            (carry / "5-b.md").write_text("Status: closed\nVerified by: `true`\n\n# t\n")
            git("add", "-A")
            git("commit", "-q", "-m", "base")
            ticket = "Status: open\n\n# t\n"
            for name, rel in (
                ("clash", f"{CARRY_REL}/8-branch.md"),
                ("clash-old", f"{CARRY_REL}/5-c.md"),
                ("fresh", f"{CARRY_REL}/9-new.md"),
            ):
                _scratch_branch(root, git, name, {rel: ticket})
            _scratch_branch(root, git, "renumber", {f"{CARRY_REL}/9-b.md": ticket},
                            deletes=(f"{CARRY_REL}/5-b.md",))
            git("checkout", "-q", INTEGRATION_BRANCH)
            (carry / "8-dev.md").write_text(ticket)
            git("add", "-A")
            git("commit", "-q", "-m", "dev files 8")
        except (OSError, subprocess.CalledProcessError) as exc:
            return [f"ticket number test could not build its repo: {exc}"]
        problems = []
        cases = (
            ("clash", 1, "8-branch.md"),
            ("clash-old", 1, "5-c.md"),
            ("fresh", 0, "no ticket number"),
            ("renumber", 0, "no ticket number"),
        )
        for branch, want_rc, want_text in cases:
            for where in ("checked out", f"from {INTEGRATION_BRANCH}"):
                git("checkout", "-q", branch if where == "checked out" else INTEGRATION_BRANCH)
                rc, out, err = _run_gate_copy(root, "--branch", branch)
                text = out + err
                # Every case lacks a review file; only the ticket check differs.
                clash = "has the number of another ticket" in text
                if (want_rc == 1) != clash or want_text not in text:
                    problems.append(
                        f"ticket number gate on {branch} ({where}): want "
                        f"{'a' if want_rc else 'no'} clash naming {want_text!r}; "
                        f"output {text[-400:]!r}"
                    )
        return problems


CHECKS = (
    check_ticket_number_clash_rule,
    check_ticket_number_gate_on_a_scratch_repo,
    check_closing_without_verified_by_is_flagged,
    check_closing_rule_edges,
    check_closing_rule_reads_git,
    check_review_requirement_by_changed_files,
    check_ticket_needs_review_rule,
    check_gate_paths_win_over_tooling_paths,
    check_review_requirement_reads_git,
    check_gate_cli_on_a_scratch_repo,
    check_extracts_common_paths,
    check_extracts_all_source_extensions,
    check_ignores_prose_and_bare_filenames,
    check_ignores_elided_paths,
    check_ignores_nested_and_vendored_copies,
    check_relevance_matches_only_on_overlap,
    check_relevance_reports_every_matched_path,
    check_relevance_normalizes_windows_separators,
    check_extract_takes_dot_slash_prefix,
    check_extract_still_rejects_nested_copies,
    check_relevance_ignores_case,
    check_extract_skips_resolution_sections,
    check_closed_section_does_not_swallow_the_rest,
    check_comments_heading_stays_open,
    check_relevance_reports_every_case_variant,
    check_relevance_empty_sides_are_safe,
    check_status_reads_from_text,
    check_blocked_is_a_known_open_status,
    check_bold_status_value_strips_to_a_known_word,
    check_disposition_reads_every_section,
    check_disposition_heading_with_trailing_text,
    check_single_typo_row_is_reported,
    check_all_typo_table_stays_loud,
    check_five_column_table_is_counted_not_dropped,
    check_escaped_pipe_in_note_parses,
    check_header_and_separator_are_not_candidates,
    check_crlf_input_parses,
    check_empty_disposition_cell_is_invalid,
    check_no_finding_spellings_are_rejected,
    check_all_clean_review_is_distinguishable_from_no_table,
    check_indented_row_is_not_silently_dropped,
    check_every_candidate_reaches_one_list,
    check_duplicate_unparsed_lines_get_distinct_numbers,
    check_defer_refuses_a_linked_ticket,
    check_open_list_skips_linked_tickets,
)


def self_test() -> int:
    # Run from a git hook, an inherited GIT_DIR would point the temp-repo
    # checks' git calls at the real repo (ticket 742). GIT_CONFIG* goes too:
    # these checks pass without the sandbox's git settings, as in
    # check_merge_to_dev.py.
    for k in [k for k in os.environ if k.startswith("GIT_")]:
        del os.environ[k]
    problems = [p for check in CHECKS for p in check()]
    if not problems:
        print(f"check_merge_ready.py pure logic ok ({len(CHECKS)} checks)")
        return 0
    for p in problems:
        print(f"  FAIL: {p}", file=sys.stderr)
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--ack-open-blockers",
        action="store_true",
        help="on phase-N/*: allow merging while Blocks: phase-N tickets are still open",
    )
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument(
        "--self-test",
        action="store_true",
        help="run the pure-logic checks for the relevant-ticket scan and exit",
    )
    ap.add_argument(
        "--product-files",
        action="store_true",
        help="print the files this branch changed that are not agent tooling, "
        "one per line, for the product review's diff; exit 1 when the changed "
        "files cannot be read or there are none",
    )
    ap.add_argument("--review", type=Path)
    ap.add_argument("--branch")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    if args.product_files:
        branch = args.branch or branch_name()
        changes, why = read_changes(branch)
        if not changes:
            print(f"changed files unknown: {why}", file=sys.stderr)
            return 1
        if not changes.names:
            # Empty output means "every changed file is tooling, skip the
            # review"; with no changed file the gate requires the review file.
            print(
                f"no file changed since the {INTEGRATION_BRANCH} merge base, so "
                f"the review file is required: review the whole branch",
                file=sys.stderr,
            )
            return 1
        own_review = review_path(branch).relative_to(ROOT).as_posix()
        for rel in product_files(changes.names, own_review, tickets_needing_review(changes)):
            print(rel)
        return 0

    if args.list_only:
        rows = list_open_carry_forward()
        if not rows:
            print("no open carry-forward tickets")
            return 0
        print(f"{'status':<10} {'blocks':<12} {'blocked by':<40} path")
        for path, status, blocks, blocked_by in rows:
            # Keep the table readable: truncate long Blocked by lines.
            bb = blocked_by if len(blocked_by) <= 40 else blocked_by[:37] + "..."
            print(
                f"{status:<10} {blocks:<12} {bb:<40} "
                f"{path.relative_to(ROOT).as_posix()}"
            )
        return 0

    # `pnpm merge-ready` runs the review and ticket check by this checkout's
    # copy, then by dev's, as `pnpm merge-to-dev` does; it skips the door's
    # `pnpm verify` and layout gate. A branch's edit to the rules in its own
    # copy (TOOLING_PATHS, GATE_PATHS) then cannot make merge-ready pass
    # where dev's copy refuses. An edit to this function can; see "Which
    # copy of the gate code runs" in scripts/merge_to_dev.py. `--branch`
    # and `--review` have no merge-to-dev twin: with them, both copies read
    # this checkout's files, so the result can differ from the door's.
    from gate_copy import merge_ready_at

    branch = args.branch or branch_name()
    if branch in ("dev", "main"):
        print(
            f"FAIL: refuse to check {branch!r}: merge-ready checks a feature or "
            f"phase branch before it merges into {INTEGRATION_BRANCH}",
            file=sys.stderr,
        )
        return 1
    print("=== merge-ready, by this checkout's copy ===")
    ready = check(
        branch=branch,
        review=args.review,
        ack_open_blockers=args.ack_open_blockers,
    )
    if ready != 0:
        return ready
    print(f"\n=== merge-ready, by {INTEGRATION_BRANCH}'s copy ===")
    ready = merge_ready_at(
        f"refs/heads/{INTEGRATION_BRANCH}", ROOT, branch, args.ack_open_blockers, args.review
    )
    if ready != 0:
        print(
            f"\nFAIL: {INTEGRATION_BRANCH}'s copy of the merge-ready check failed "
            f"(this checkout's copy passed)",
            file=sys.stderr,
        )
        return ready
    print(f"\nmerge-ready: ok (this checkout's copy and {INTEGRATION_BRANCH}'s copy)")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    raise SystemExit(main())

#!/usr/bin/env python3
"""Checks for the verdict of scripts/check_desktop_tab.py: no server, no build.

Follows the check_merge_to_dev.py convention -- a standalone script of small
checks, not a pytest suite. The rest of the desktop gate needs go, make and
Chrome, so it is run by hand (`pnpm desktop-gate:check`), not here.

    python scripts/check_desktop_tab_verdict.py

Exit 0 ok, 1 a check failed.
"""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_desktop_tab as g  # noqa: E402
import go_env  # noqa: E402
from _fork_gate import ForkGateError, require_pinned_fork  # noqa: E402

POOL_FIXTURE = g.FORK_ROOT / "ui/features/upgrades/model/pool_source.cells.fixture.json"

# GOFLAGS the caller has -> GOFLAGS the build gets (ticket 856)
GOFLAGS_CASES = [
    ("", "-buildvcs=false"),
    ("-mod=mod", "-mod=mod -buildvcs=false"),
    ("-buildvcs=false", "-buildvcs=false"),
    ("-mod=mod -buildvcs=true", "-mod=mod -buildvcs=true"),
    ("--buildvcs=false", "--buildvcs=false"),
    ("-buildvcs", "-buildvcs"),
]

# (bytes_rc, gate_ok, golden_rc) -> expected verdict
CASES = [
    ((0, True, 0), True),
    ((1, True, 0), False),  # ticket 627: a byte mismatch printed PASS
    ((0, False, 0), False),
    ((0, True, 1), False),
]

# (bytes_rc, gate_ok) -> may --update-golden write?
GOLDEN_CASES = [
    ((0, True), True),
    ((1, True), False),  # a golden from a bundle that is not dist
    ((0, False), False),
]

# per-spec exit codes -> the command's exit code
OVERALL_CASES = [
    ([0, 0, 0, 0], 0),
    ([0, 1, 0, 0], 1),
    ([0, 1, 2, 0], 2),  # a spec nobody judged outranks a failure
    ([2], 2),
]

CAP = 40

# An uncapped (--full) run lists every eligible item but the worn ones (ticket
# 854): (spec, eligibleCount, rowCount) -> does (e) pass? The 2026-11-07 runs
# at fork c9bb0acd3 read enh 1024 rows of 1039 (15 worn items in the pool) and
# rogue 809 of 826 (17); fork 690fcdeb5 (ticket 753) then took 2 items out of
# every pool, none of them worn, so the same gear now gives 1022 of 1037 and
# 807 of 824.
FULL_CASES = [
    (("enh", 1037, 1022), True),
    (("enh", 1037, 1037), False),  # every eligible item listed: the old fallback
    (("enh", 1037, 1024), False),  # the 2026-11-07 row count on today's pool
    (("enh", 1039, 1024), False),  # the 2026-11-07 run: the pool has moved
    (("rogue", 824, 807), True),
    (("rogue", 824, 809), False),
    (("rogue", 826, 809), False),
]


def passing_readback(spec: str) -> dict:
    """A readback that meets (a)-(f) for `spec` at the gate's phase and cap."""
    return {
        "servedWorker": {"wasmRefs": 0, "readyFalse": 1},
        "runner": "WorkerPoolSimRunner",
        "requests": {"bulkSimAsync": 0, "raidSimAsync": 1},
        "workerSessionsAttached": 1,
        "done": True,
        "runTimedOut": False,
        "candidatesRequested": CAP,
        "eligibleCount": g.GATED[(spec, g.DESKTOP_PHASE)].expected_eligible,
        "rowCount": g.GATED[(spec, g.DESKTOP_PHASE)].capped_rows[CAP],
        "panicHit": False,
    }


def gate_ok(rb: dict, spec: str, candidates: int = CAP) -> bool:
    with contextlib.redirect_stdout(io.StringIO()):
        ok, _ = g.assert_gate(rb, candidates, spec, g.DESKTOP_PHASE)
    return ok


def full_readback(spec: str, eligible: int, rows: int) -> dict:
    return {**passing_readback(spec), "candidatesRequested": 0,
            "eligibleCount": eligible, "rowCount": rows}


def full_problems() -> list[str]:
    """(e) on an uncapped run: ticket 854's numbers, then each spec's own pins
    (expected_eligible less worn_in_pool), which pass, and one row more,
    which fails."""
    problems = [
        f"uncapped (e) for {spec} eligible {eligible} rows {rows} gave {got}, "
        f"want {want}"
        for (spec, eligible, rows), want in FULL_CASES
        if (got := gate_ok(full_readback(spec, eligible, rows), spec, 0)) != want
    ]
    for spec in g.gated_specs(g.DESKTOP_PHASE):
        run = g.GATED[(spec, g.DESKTOP_PHASE)]
        rows = run.expected_eligible - run.worn_in_pool
        if not gate_ok(full_readback(spec, run.expected_eligible, rows), spec, 0):
            problems.append(f"{spec}: uncapped (e) fails on {rows} rows")
        if gate_ok(full_readback(spec, run.expected_eligible, rows + 1), spec, 0):
            problems.append(f"{spec}: uncapped (e) passed on {rows + 1} rows")
    return problems


def table_problems() -> list[str]:
    """Every gated spec's counts fit together and it has one golden, and
    every committed golden belongs to a gated spec, so the default run checks
    each golden on disk."""
    phase = g.DESKTOP_PHASE
    specs = g.gated_specs(phase)
    problems = [] if len(specs) > 1 else [f"gated_specs({phase}) gave {specs}"]
    for spec in specs:
        run = g.GATED[(spec, phase)]
        if run.expected_eligible > run.pool_cap:
            problems.append(f"{spec}: expected_eligible {run.expected_eligible} "
                            f"> pool_cap {run.pool_cap}")
        rows = run.capped_rows.get(CAP)
        if rows is None or rows > CAP:
            problems.append(f"{spec}: capped_rows at cap {CAP} is {rows}")
        path = g.golden_path(spec, phase, CAP)
        if not path.is_file():
            problems.append(f"{spec}: no golden at {path.name}")
            continue
        golden = json.loads(path.read_text(encoding="utf-8"))
        held = (golden.get("spec"), golden.get("phase"),
                golden.get("candidatesRequested"), golden.get("rowCount"))
        if held != (spec, phase, CAP, rows):
            problems.append(f"{path.name}: spec/phase/cap/rowCount {held}, "
                            f"want {(spec, phase, CAP, rows)}")
    on_disk = {p.name for p in g.GOLDEN_DIR.glob("golden-*.json")}
    gated = {g.golden_path(s, phase, CAP).name for s in specs}
    if on_disk != gated:
        problems.append(f"goldens on disk {sorted(on_disk)} != gated {sorted(gated)}")
    return problems


def pool_count_problems(cells: dict) -> list[str]:
    """Each gated spec's pool_cap is its fixture cell's include size, and its
    expected_eligible is the exclude size less the hand-rule counts (ticket
    884: a fork change moved every cell and the pins went stale unseen)."""
    problems = []
    for spec in g.gated_specs(g.DESKTOP_PHASE):
        run = g.GATED[(spec, g.DESKTOP_PHASE)]
        name = f"{spec}-p{g.DESKTOP_PHASE}"
        cell = cells.get(name)
        if not isinstance(cell, dict):
            problems.append(f"{spec}: the pool fixture has no cell {name}")
            continue
        if run.pool_cap != cell.get("include"):
            problems.append(f"{spec}: pool_cap {run.pool_cap}, fixture {name} "
                            f"include {cell.get('include')}")
        exclude = cell.get("exclude")
        want = (exclude - run.hand_rule_off_hand_only - run.hand_rule_one_handers
                if isinstance(exclude, int) else None)
        if run.expected_eligible != want:
            problems.append(
                f"{spec}: expected_eligible {run.expected_eligible}, fixture "
                f"{name} exclude {exclude} - {run.hand_rule_off_hand_only} "
                f"off-hand-only - {run.hand_rule_one_handers} one-handers = {want}")
    return problems


def fixture_problems() -> list[str]:
    """pool_count_problems against the pinned fork's pool fixture, and a
    check that it reports a cell one off. Skips, as the other fork gates do
    (_fork_gate.py), when the fork clone is absent."""
    check = "desktop-gate pool fixture check"
    if not g.FORK_ROOT.is_dir():
        print(f"{check}: skipped -- vendor/tbc-new-fork is absent (it is "
              "gitignored, so a fresh clone has none). Clone the fork to check "
              "GATED's pool counts against its pool fixture.")
        return []
    try:
        require_pinned_fork(check, g.FORK_ROOT)
    except ForkGateError as exc:
        return [exc.message]
    try:
        cells = json.loads(POOL_FIXTURE.read_text(encoding="utf-8"))["cells"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"{check}: could not read cells from {POOL_FIXTURE}: {exc}"]
    return cells_problems(cells)


def cells_problems(cells: dict) -> list[str]:
    """pool_count_problems on the fixture's cells, plus a check that it
    reports the first gated spec's cell one off."""
    check = "desktop-gate pool fixture check"
    problems = pool_count_problems(cells)
    # The one-off self-test needs a whole cell; a missing or broken cell is
    # already a problem above.
    if problems:
        return problems
    spec = g.gated_specs(g.DESKTOP_PHASE)[0]
    name = f"{spec}-p{g.DESKTOP_PHASE}"
    for size in ("include", "exclude"):
        moved = {**cells, name: {**cells[name], size: cells[name][size] + 1}}
        if not pool_count_problems(moved):
            problems.append(f"{check}: passed with {name} {size} one too high")
    return problems


def missing_cell_problems() -> list[str]:
    """A fixture without a gated spec's cell is reported, not a crash."""
    spec = g.gated_specs(g.DESKTOP_PHASE)[0]
    name = f"{spec}-p{g.DESKTOP_PHASE}"
    try:
        got = cells_problems({})
    except Exception as exc:  # noqa: BLE001 -- the crash is what this checks
        return [f"cells_problems({{}}) raised {exc!r}, want a 'no cell {name}' problem"]
    if not any(f"no cell {name}" in p for p in got):
        return [f"cells_problems({{}}) gave {got!r}, want a 'no cell {name}' problem"]
    return []


def harness_problems() -> list[str]:
    problems = []
    out = Path("out.json")
    for spec in g.gated_specs(g.DESKTOP_PHASE):
        args = g.harness_args(out, CAP, spec, g.DESKTOP_PHASE)
        if args is None:
            problems.append(f"{spec}: harness_args gave no command")
            continue
        run = g.GATED[(spec, g.DESKTOP_PHASE)]
        preset_tab, preset = run.preset_tab, run.preset
        page = args[args.index("--page") + 1] if "--page" in args else None
        if page != run.page:
            problems.append(f"{spec}: harness --page {page}")
        if args[args.index("--preset") + 1] != preset:
            problems.append(f"{spec}: harness --preset is not {preset!r}")
        # run-tab-cdp.mjs stops a page with no phase tabs that gets one.
        has_tab = "--preset-tab" in args
        if has_tab != (preset_tab is not None) or (
            has_tab and args[args.index("--preset-tab") + 1] != preset_tab
        ):
            problems.append(f"{spec}: harness preset tab args wrong for {preset_tab!r}")
    if g.harness_args(out, CAP, "no-such-spec", g.DESKTOP_PHASE) is not None:
        problems.append("harness_args ran an unpinned spec")
    return problems


def assertion_problems() -> list[str]:
    """(e) passes on each spec's own pinned numbers and fails one off."""
    problems = []
    for spec in g.gated_specs(g.DESKTOP_PHASE):
        try:
            rb = passing_readback(spec)
        except KeyError:
            continue  # table_problems names the missing cap-40 row count

        if not gate_ok(rb, spec):
            problems.append(f"{spec}: (a)-(f) fail on its pinned numbers")
        for field in ("eligibleCount", "rowCount"):
            if gate_ok({**rb, field: rb[field] + 1}, spec):
                problems.append(f"{spec}: (e) passed with {field} one too high")
    return problems


def golden_readback(spec: str) -> dict:
    """A readback that meets (a)-(f) and matches the spec's committed golden."""
    path = g.golden_path(spec, g.DESKTOP_PHASE, CAP)
    golden = json.loads(path.read_text(encoding="utf-8"))
    return {**passing_readback(spec), **{f: golden.get(f) for f in g.GOLDEN_FIELDS}}


@contextlib.contextmanager
def patched(**attrs: object):
    old = {name: getattr(g, name) for name in attrs}
    for name, value in attrs.items():
        setattr(g, name, value)
    try:
        yield
    finally:
        for name, value in old.items():
            setattr(g, name, value)


def quietly(fn, *args, **kwargs):
    """fn's result, or a description of what it raised; output discarded."""
    with contextlib.redirect_stdout(io.StringIO()), \
            contextlib.redirect_stderr(io.StringIO()):
        try:
            return fn(*args, **kwargs)
        except (Exception, SystemExit) as exc:  # noqa: BLE001 -- reported as a problem
            return f"raised {type(exc).__name__}: {exc}"


def check_spec_problems() -> tuple[list[str], int]:
    """check_spec's branches, with a stand-in harness and no server. Returns
    (problems, cases run)."""
    problems: list[str] = []
    spec, phase = "ret", g.DESKTOP_PHASE
    calls: dict[str, list] = {"write": [], "golden": []}

    def fake_write(*a: object) -> None:
        calls["write"].append(a)

    def fake_golden(*a: object) -> int:
        calls["golden"].append(a)
        return 0

    def harness_giving(rb: dict):
        return lambda *_a: rb

    try:
        good = golden_readback(spec)
    except (OSError, KeyError):
        return problems, 0  # table_problems names the missing pin or golden
    broken = {**good, "panicHit": True}
    run = g.GATED[(spec, phase)]
    uncapped = full_readback(spec, run.expected_eligible,
                             run.expected_eligible - run.worn_in_pool)
    absent = g.ROOT / "data/desktop-gate/golden-absent-for-verdict-check.json"

    # (name, readback, bytes_rc, update_golden, candidates,
    #  want rc, want golden writes, want check_golden calls)
    cases = [
        ("--update-golden after (a)-(f) fail", broken, 0, True, CAP, 1, 0, 0),
        ("--update-golden after a byte mismatch", good, 1, True, CAP, 1, 0, 0),
        ("--full", uncapped, 0, False, 0, 0, 0, 0),
        ("(a)-(f) fail", broken, 0, False, CAP, 1, 0, 0),
    ]
    for name, rb, brc, update, cand, want, writes, goldens in cases:
        calls["write"].clear()
        calls["golden"].clear()
        with patched(write_golden=fake_write, check_golden=fake_golden):
            got = quietly(g.check_spec, spec, phase, cand, brc, update,
                          harness_giving(rb))
        seen = (got, len(calls["write"]), len(calls["golden"]))
        if seen != (want, writes, goldens):
            problems.append(f"check_spec {name}: (rc, golden writes, (h) calls) "
                            f"{seen}, want {(want, writes, goldens)}")

    with patched(write_golden=fake_write, golden_path=lambda *_a: absent):
        got = quietly(g.check_spec, spec, phase, CAP, 0, False,
                      harness_giving(good))
    if got != 2:
        problems.append(f"check_spec with no golden gave {got}, want 2")

    # The first spec's harness crashes; the next spec must still be judged.
    ran: list[str] = []

    def crash_first(_out: Path, _cand: int, s: str, _phase: int) -> dict:
        ran.append(s)
        if s == "ret":
            raise g.HarnessFailed("stand-in crash")
        return golden_readback(s)

    with patched(write_golden=fake_write):
        got = quietly(g.check_specs, ["ret", "mage"], phase, CAP, 0, False,
                      crash_first)
    if got != {"ret": 2, "mage": 0} or ran != ["ret", "mage"]:
        problems.append(f"check_specs after a harness crash gave {got} "
                        f"(harness ran for {ran}), want "
                        "{'ret': 2, 'mage': 0} for ['ret', 'mage']")
    return problems, len(cases) + 2


def run_harness_problems() -> tuple[list[str], int]:
    """The real run_harness with a stub subprocess: each way the harness gives
    nothing to judge must raise HarnessFailed, which check_specs turns into
    rc 2 for that spec and goes on; a SystemExit would stop every later spec.
    Returns (problems, cases run)."""
    problems: list[str] = []
    spec, phase = "ret", g.DESKTOP_PHASE
    readback = {"rowCount": 1}

    # (name, spec, harness rc, what the harness writes at --out or None,
    #  want: "HarnessFailed" or the parsed readback)
    cases = [
        ("unknown spec", "no-such-spec", 0, json.dumps(readback), "HarnessFailed"),
        ("harness rc 3", spec, 3, json.dumps(readback), "HarnessFailed"),
        ("rc 0, no JSON, stale file before", spec, 0, None, "HarnessFailed"),
        ("rc 0, JSON does not parse", spec, 0, "not json", "HarnessFailed"),
        ("rc 0, valid JSON", spec, 0, json.dumps(readback), readback),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp)
        out = scratch / "readback.json"
        for name, s, rc, written, want in cases:
            # A stale passing readback from an earlier run: run_harness must
            # delete it, or a harness that writes nothing would be judged on it.
            out.write_text(json.dumps(readback), encoding="utf-8")

            def fake_run(args: list[str], written: str | None = written,
                         rc: int = rc, **_kw: object):
                if written is not None:
                    Path(args[args.index("--out") + 1]).write_text(
                        written, encoding="utf-8")
                return types.SimpleNamespace(returncode=rc)

            stub = types.SimpleNamespace(run=fake_run)
            with patched(SCRATCH=scratch, subprocess=stub):
                got = quietly(g.run_harness, out, CAP, s, phase)
            if want == "HarnessFailed":
                ok = isinstance(got, str) and got.startswith("raised HarnessFailed")
            else:
                ok = got == want
            if not ok:
                problems.append(f"run_harness {name} gave {got!r}, want {want!r}")
    return problems, len(cases)


def build_env_problems() -> list[str]:
    """build() hands make the caller's GOFLAGS, read through `go env` so a
    `go env -w` value counts, with VCS stamping turned off."""
    calls: list[tuple[list[str], dict | None]] = []

    def fake_run(args: list[str], **kw: object):
        calls.append((args, kw.get("env")))
        if args[:2] == ["go", "env"]:
            return types.SimpleNamespace(returncode=0, stdout="-mod=mod\n")
        return types.SimpleNamespace(returncode=0)

    stub = types.SimpleNamespace(run=fake_run, PIPE=subprocess.PIPE,
                                 DEVNULL=subprocess.DEVNULL)
    real = go_env.subprocess
    go_env.subprocess = stub
    try:
        with patched(subprocess=stub):
            got = quietly(g.build)
    finally:
        go_env.subprocess = real
    makes = [(args, env) for args, env in calls
             if args[0] == "make" and "-q" not in args]
    # Arguments only: the environment holds the caller's secrets.
    if got is not None or len(makes) != 2:
        return [f"build() gave {got!r} with make calls "
                f"{[args for args, _ in makes]!r}"]
    problems = []
    for args, env in makes:
        flags = (env or {}).get("GOFLAGS")
        if flags != "-mod=mod -buildvcs=false":
            problems.append(f"build() ran {' '.join(args[3:])} with GOFLAGS "
                            f"{flags!r}, want '-mod=mod -buildvcs=false'")
    return problems


BUNDLE_STEPS = [
    ["node", "node_modules/typescript/bin/tsc", "--noEmit"],
    ["node", "--import", "tsx", "vite.build-workers.mts"],
    ["npx", "vite", "build"],
]

# The bundle's generated inputs: make would regenerate them after the bundle
# was built and so build it again, through `npx tsx`.
GEN = "make proto go-to-ts"
# Whether make would rebuild the bundle: asked of the stamp its bundle rule
# touches.
QUERY = "make -q dist/tbc/bundle/.dirstamp"

# (name, `make -q` rc for the bundle stamp, the command that fails or None)
#  -> (commands run in order, stamp touched, build's result)
BUNDLE_CASES = [
    ("bundle out of date", 1, None,
     [GEN, QUERY, *(" ".join(s) for s in BUNDLE_STEPS), "make"], True, None),
    ("bundle up to date", 0, None, [GEN, QUERY, "make"], False, None),
    ("vite build fails", 1, "npx vite build",
     [GEN, QUERY, *(" ".join(s) for s in BUNDLE_STEPS)], False,
     "raised SystemExit: 2"),
    ("generating the inputs fails", 1, GEN, [GEN], False,
     "raised SystemExit: 2"),
]


def bundle_build_problems() -> tuple[list[str], int]:
    """build() builds the user bundle itself, without the fixture flag, when
    make would rebuild it: make's own bundle rule runs `npx tsx`, which the
    sandbox refuses (ticket 860). Returns (problems, cases run)."""
    problems: list[str] = []
    for name, q_rc, failing, want_cmds, want_touch, want_got in BUNDLE_CASES:
        cmds: list[str] = []
        leaks: list[str] = []

        def fake_run(args: list[str], q_rc: int = q_rc,
                     failing: str | None = failing, **kw: object):
            if args[:2] == ["go", "env"]:
                return types.SimpleNamespace(returncode=0, stdout="\n")
            line = " ".join(args)
            if args[0] == "make":
                targets = [a for a in args[1:] if a not in ("-C", str(g.FORK_ROOT))]
                line = ("make" if targets == ["wowsimtbc"]
                        else " ".join(["make", *targets]))
            elif kw.get("cwd") != str(g.FORK_ROOT):
                problems.append(f"build {name}: {line} ran in {kw.get('cwd')!r}")
            if args[0] != "make" and not g.DIST.is_dir():
                problems.append(f"build {name}: {line} ran with no dist/tbc")
            env = kw.get("env") or {}
            if args[0] != "make" and "VITE_TBC_TAB_FIXTURES" in env:
                leaks.append(line)
            cmds.append(line)
            rc = q_rc if line == QUERY else int(line == failing)
            return types.SimpleNamespace(returncode=rc)

        stub = types.SimpleNamespace(run=fake_run, PIPE=subprocess.PIPE,
                                     DEVNULL=subprocess.DEVNULL)
        real = go_env.subprocess
        go_env.subprocess = stub
        try:
            with tempfile.TemporaryDirectory() as tmp, patched(
                    subprocess=stub, DIST=Path(tmp) / "dist/tbc",
                    BUNDLE_STAMP=Path(tmp) / "dist/tbc/bundle/.dirstamp"):
                old_flag = g.os.environ.get("VITE_TBC_TAB_FIXTURES")
                g.os.environ["VITE_TBC_TAB_FIXTURES"] = "1"
                try:
                    got = quietly(g.build)
                finally:
                    if old_flag is None:
                        g.os.environ.pop("VITE_TBC_TAB_FIXTURES", None)
                    else:
                        g.os.environ["VITE_TBC_TAB_FIXTURES"] = old_flag
                touched = g.BUNDLE_STAMP.is_file()
        finally:
            go_env.subprocess = real
        seen = (cmds, touched, got)
        if seen != (want_cmds, want_touch, want_got):
            problems.append(f"build {name}: (commands, stamp touched, result) "
                            f"{seen}, want {(want_cmds, want_touch, want_got)}")
        if leaks:
            problems.append(f"build {name}: the fixture flag reached {leaks}")
    return problems, len(BUNDLE_CASES)


HEAD = "a" * 40

# What main records about one gate run before the specs run.
FACTS = {"forkCommit": HEAD, "forkClean": True, "built": True, "serveArgs": []}


def gate_run(**changes: object) -> dict:
    """The provenance check_spec stamps on a passing cap-40 run."""
    return {**FACTS, "bytesRc": 0, "phase": g.DESKTOP_PHASE,
            "candidates": CAP, **changes}


# (name, the last run's provenance, fork HEAD now, fork clean now, phase,
#  candidates) -> may --accept-last write?
ACCEPT_CASES = [
    ("a clean built run at HEAD", gate_run(), HEAD, True, g.DESKTOP_PHASE, CAP, True),
    ("no provenance", None, HEAD, True, g.DESKTOP_PHASE, CAP, False),
    ("run at another commit", gate_run(forkCommit="b" * 40), HEAD, True,
     g.DESKTOP_PHASE, CAP, False),
    ("fork HEAD unknown", gate_run(forkCommit="unknown"), "unknown", True,
     g.DESKTOP_PHASE, CAP, False),
    ("tree dirty during the run", gate_run(forkClean=False), HEAD, True,
     g.DESKTOP_PHASE, CAP, False),
    ("tree dirty now", gate_run(), HEAD, False, g.DESKTOP_PHASE, CAP, False),
    ("--no-build run", gate_run(built=False), HEAD, True, g.DESKTOP_PHASE, CAP, False),
    ("--serve-args run", gate_run(serveArgs=["--wasm=true"]), HEAD, True,
     g.DESKTOP_PHASE, CAP, False),
    ("byte mismatch", gate_run(bytesRc=1), HEAD, True, g.DESKTOP_PHASE, CAP, False),
    ("another phase", gate_run(), HEAD, True, g.DESKTOP_PHASE + 1, CAP, False),
    ("another cap", gate_run(), HEAD, True, g.DESKTOP_PHASE, 20, False),
    ("uncapped", gate_run(candidates=0), HEAD, True, g.DESKTOP_PHASE, 0, False),
]


def accept_last_problems() -> tuple[list[str], int]:
    """--accept-last on a run check_spec recorded: it writes a golden only
    from a run that passed (a)-(f) at the clean fork HEAD. Returns (problems,
    cases run)."""
    problems: list[str] = []
    spec, phase = "ret", g.DESKTOP_PHASE
    writes: list[tuple] = []

    def fake_write(*a: object) -> None:
        writes.append(a)

    good = {**passing_readback(spec), "rows": [], "aboveCutoffItems": [],
            "baselineDps": 1.0}
    broken = {**good, "panicHit": True}
    cases = [
        # (name, readback the harness gives or None for no last run, facts,
        #  HEAD at accept time, want rc, want golden writes)
        ("recorded passing run", good, FACTS, HEAD, 0, 1),
        ("no last run", None, FACTS, HEAD, 2, 0),
        ("(a)-(f) fail", broken, FACTS, HEAD, 1, 0),
        ("fork moved since the run", good, FACTS, "b" * 40, 1, 0),
        ("run recorded no provenance", good, None, HEAD, 1, 0),
    ]
    for name, rb, facts, head, want, want_writes in cases:
        writes.clear()
        with tempfile.TemporaryDirectory() as tmp, patched(
                SCRATCH=Path(tmp) / "desktop-gate", write_golden=fake_write,
                check_golden=lambda *_a: 0, fork_head=lambda: head,
                fork_clean=lambda: True):
            if rb is not None and facts is None:
                # A readback saved before runs carried provenance.
                g.SCRATCH.mkdir(parents=True)
                g.last_run_path(spec).write_text(json.dumps(rb), encoding="utf-8")
            elif rb is not None:
                quietly(g.check_spec, spec, phase, CAP, 0, False,
                        lambda *_a, rb=rb: rb, facts)
            got = quietly(g.accept_last, spec, phase, CAP)
        if (got, len(writes)) != (want, want_writes):
            problems.append(f"accept_last {name}: (rc, golden writes) "
                            f"{(got, len(writes))}, want {(want, want_writes)}")
        elif want_writes and writes[0][0].get("gateRun") is None:
            problems.append(f"accept_last {name}: wrote from a readback "
                            "without the recorded provenance")
    return problems, len(cases)


def args_for(*argv: str):
    return g.parser().parse_args(list(argv))


# (name, argv, rc, facts, fork HEAD when the run ends) -> write the desktop lock?
LOCK_CASES = [
    ("default green run", [], 0, FACTS, HEAD, True),
    ("red run", [], 1, FACTS, HEAD, False),
    ("could not run", [], 2, FACTS, HEAD, False),
    ("--spec", ["--spec", "ret"], 0, FACTS, HEAD, False),
    ("--full", ["--full"], 0, FACTS, HEAD, False),
    ("--update-golden", ["--update-golden"], 0, FACTS, HEAD, False),
    ("--no-build", ["--no-build"], 0, {**FACTS, "built": False}, HEAD, False),
    ("--serve-args", ["--serve-args=--wasm=true"], 0,
     {**FACTS, "serveArgs": ["--wasm=true"]}, HEAD, False),
    ("--candidates 20", ["--candidates", "20"], 0, FACTS, HEAD, False),
    ("--phase 5", ["--phase", "5"], 0, FACTS, HEAD, False),
    ("dirty fork", [], 0, {**FACTS, "forkClean": False}, HEAD, False),
    ("fork moved during the run", [], 0, FACTS, "b" * 40, False),
    ("fork HEAD unknown", [], 0, {**FACTS, "forkCommit": "unknown"}, "unknown", False),
]


def desktop_lock_problems() -> tuple[list[str], int]:
    """The lock a green default run writes: its fields, and a goldens digest
    that moves with any golden's bytes. Returns (problems, cases run)."""
    problems: list[str] = []
    specs = g.gated_specs(g.DESKTOP_PHASE)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        copies = {}
        for spec in specs:
            copy = root / f"golden-{spec}.json"
            copy.write_bytes(g.golden_path(spec, g.DESKTOP_PHASE, CAP).read_bytes())
            copies[spec] = copy
        lock = root / "data/wowsims-fork-desktop.lock.json"
        with patched(golden_path=lambda s, *_a: copies[s], DESKTOP_LOCK=lock):
            before = g.goldens_digest(specs, g.DESKTOP_PHASE, CAP)
            last = copies[specs[-1]]
            original = last.read_bytes()
            last.write_bytes(original + b" ")
            moved = g.goldens_digest(specs, g.DESKTOP_PHASE, CAP)
            last.write_bytes(original)
            again = g.goldens_digest(specs, g.DESKTOP_PHASE, CAP)
            quietly(g.write_desktop_lock, specs, HEAD)
        if moved == before or again != before:
            problems.append("goldens_digest does not follow the goldens' bytes")
        try:
            doc = json.loads(lock.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return problems + [f"write_desktop_lock wrote no lock: {exc}"], 2
        want = {"forkCommit": HEAD, "goldensDigest": before, "specs": specs}
        got = {k: doc.get(k) for k in want}
        if got != want or not isinstance(doc.get("cpuCount"), int) \
                or not doc.get("passedAt"):
            problems.append(f"desktop lock {doc!r}, want {want!r} with "
                            "cpuCount and passedAt")
    return problems, 2


# (name, lock on disk or None, goldens digest now) -> words the line holds
LAST_PASS_CASES = [
    ("no lock", None, "d1", "no record"),
    ("same goldens", {"forkCommit": HEAD, "passedAt": "t", "goldensDigest": "d1"},
     "d1", f"{HEAD} at t with these goldens"),
    ("other goldens", {"forkCommit": HEAD, "passedAt": "t", "goldensDigest": "d0"},
     "d1", "other goldens"),
]


def main() -> int:
    problems = [
        f"goflags_without_vcs_stamp({flags!r}) gave {got!r}, want {want!r}"
        for flags, want in GOFLAGS_CASES
        if (got := go_env.goflags_without_vcs_stamp(flags)) != want
    ] + [
        f"gate_passed{args} gave {got}, want {want}"
        for args, want in CASES
        if (got := g.gate_passed(*args)) != want
    ] + [
        f"golden_refusal{args} gave {got!r}, want a refusal: {not want}"
        for args, want in GOLDEN_CASES
        if ((got := g.golden_refusal(*args)) is None) != want
    ] + [
        f"overall_rc({rcs}) gave {got}, want {want}"
        for rcs, want in OVERALL_CASES
        if (got := g.overall_rc(rcs)) != want
    ] + table_problems() + fixture_problems() + missing_cell_problems() + harness_problems() \
        + assertion_problems() + full_problems() + build_env_problems()
    spec_problems, spec_cases = check_spec_problems()
    problems += spec_problems
    harness_run_problems, harness_run_cases = run_harness_problems()
    problems += harness_run_problems
    problems += [
        f"accept_refusal {name} gave {got!r}, want a refusal: {not want}"
        for name, run, head, clean, phase, cand, want in ACCEPT_CASES
        if ((got := g.accept_refusal(run, head, clean, phase, cand)) is None) != want
    ] + [
        f"lock_due {name} gave {got}, want {want}"
        for name, argv, rc, facts, head, want in LOCK_CASES
        if (got := g.lock_due(args_for(*argv), rc, facts, head)) != want
    ] + [
        f"last_pass_line {name} gave {got!r}, want it to hold {want!r}"
        for name, lock, digest, want in LAST_PASS_CASES
        if want not in (got := g.last_pass_line(lock, digest))
    ]
    extra = 0
    for check in (accept_last_problems, desktop_lock_problems, bundle_build_problems):
        found, cases = check()
        problems += found
        extra += cases
    for p in problems:
        print(f"  FAIL: {p}", file=sys.stderr)
    if problems:
        return 1
    count = (len(GOFLAGS_CASES) + len(CASES) + len(GOLDEN_CASES)
             + len(OVERALL_CASES) + len(FULL_CASES) + spec_cases + harness_run_cases + 2
             + len(ACCEPT_CASES) + len(LOCK_CASES) + len(LAST_PASS_CASES) + extra)
    print(f"check_desktop_tab_verdict.py ok ({count} verdict cases, "
          f"{len(g.gated_specs(g.DESKTOP_PHASE))} gated specs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

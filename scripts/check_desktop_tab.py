#!/usr/bin/env python3
"""Desktop-transport gate for the upgrades tab.

Proves the tab runs on the **packaged desktop binary**, served by the embedded
Go server, and cannot pass on a page served by vite. Since ticket 403 the tab
takes the per-candidate loop on both transports, so the desktop signature is a
native-served page whose sims go out as `raidSimAsync` over HTTP — not a bulk
RPC. This gate rests on three independent signals the CDP harness
(`run-tab-cdp.mjs`) measures and this script judges:

  S1 runner class          data-runner attribute the tab writes; WorkerPoolSimRunner
                           on both transports since 403, so it is necessary and
                           never sufficient -- (a) and (c) carry the transport
  S2 native sim requests    /raidSimAsync responses summed over every worker CDP
                           session, with zero /bulkSimAsync (independent of
                           anything the tab reports)
  S3 served worker body     sim_worker.js has zero WebAssembly refs (embedded
                           server rewrites it to net_worker.js) -- this is what
                           a vite-served page cannot fake

Signal S4 and its check (g) are removed: they counted "[upgrades] screening
fell back" console lines, which nothing prints since the bulk screening pass
was deleted (ticket 567). The other letters keep their meaning.

and a comparison of each gated spec's ranking output against its committed
golden readback (h), which is the only automatic check on DPS values, row order
and the above-cutoff set. See `data/desktop-gate/README.md`.

**Not in `pnpm verify`** (the brief's C23): this needs go, make and Chrome, and
CI has none. Run it by hand before a fork re-pin that `dev` will receive
(ADR-0036 Consequence 1; `docs/agents/upstream-catch-up.md` § 5).

Modes:
  (default)         build unless --no-build (the user bundle without the
                    fixture flag when make would rebuild it, then make
                    wowsimtbc), start the packaged binary on :3333, run the byte check, then for every gated
                    spec (GATED at --phase) run the harness at
                    --candidates (default 40) and assert (a)-(f) and (h).
                    --spec S runs one spec. --full uncaps and skips (h) (no
                    golden for an uncapped run). A byte mismatch fails the gate.
                    A green run of every gated spec on a clean, built fork
                    writes data/wowsims-fork-desktop.lock.json; a red run
                    prints the commit it names and whether that pass used
                    today's goldens.
  --serve-args S    extra flags for the server (e.g. "--usefs=true --wasm=true"
                    for the N1 negative).
  --update-golden   after the byte check and (a)-(f) pass, rewrite the committed
                    golden readback of each spec run. A deliberate act -- read
                    data/desktop-gate/README.md first.
  --accept-last     write each spec's golden from its last run (the one that
                    printed the diff), after re-running (a)-(f) on it, when
                    that run was built, at the clean fork HEAD, with no byte
                    mismatch and no --serve-args. No build, no server.
  --bytes-only      just the Q1 byte comparison of dist/tbc against the origin.
  --compare A B     just T1-T4 on two existing readback JSONs (--cross-transport
                    reports T3 without asserting it).

Exit 0 pass, 1 a failing assertion or finding, 2 could not run.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import signal
import socket
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import go_env

ROOT = Path(__file__).resolve().parent.parent
FORK_ROOT = ROOT / "vendor/tbc-new-fork"
DIST = FORK_ROOT / "dist/tbc"
HARNESS = ROOT / "scripts/tab-harness/run-tab-cdp.mjs"
SCRATCH = ROOT / ".scratch/desktop-gate"
GOLDEN_DIR = ROOT / "data/desktop-gate"
# Written by a green default run (lock_due): the last fork commit every
# gated spec passed at, and a digest of the goldens it passed against.
DESKTOP_LOCK = ROOT / "data/wowsims-fork-desktop.lock.json"
# The fork makefile rebuilds the bundle only when a source is newer than
# this stamp (makefile, `$(OUT_DIR)/bundle/.dirstamp`).
BUNDLE_STAMP = DIST / "bundle/.dirstamp"

# The three readback fields (h) compares. A whitelist, not a blocklist: every
# other key a readback carries -- wall clock, request counts, provenance -- is
# ignored by construction. Comparing a field that varies run to run would make
# the gate flap red, which trains reflexive regeneration and destroys the
# coverage this check exists to provide.
GOLDEN_FIELDS = ("rows", "aboveCutoffItems", "baselineDps")

def golden_note(spec: str, phase: int, candidates: int, preset: str) -> str:
    return (
        "Golden readback for scripts/check_desktop_tab.py check (h): rows, "
        f"aboveCutoffItems and baselineDps of a {spec} phase-{phase} "
        f"cap-{candidates} run from the {preset} gear preset on the desktop "
        "(HTTP) transport. The file records the output of a run that passed "
        "checks (a)-(f); it does not say the ranking is right. A known defect "
        "of a spec's golden is listed in README.md beside this file. The gate "
        "fails when a run differs from these three fields; every other field "
        "here is provenance. Regenerate ONLY when a change is meant to alter "
        "this spec's output (fork re-pin, pool rule change, intended ranking "
        "change) and after the printed diff is explained: pnpm "
        f"desktop-gate:check --spec {spec} --update-golden, then commit with the "
        "reason in the body. A red gate is a finding, not a prompt to regenerate."
    )


def golden_path(spec: str, phase: int, candidates: int) -> Path:
    return GOLDEN_DIR / f"golden-{spec}-p{phase}-cap{candidates}.json"

CHECK_NAME = "desktop-gate"
PORT = 3333
ORIGIN = f"http://localhost:{PORT}"

# The phase the gate ranks, and the gear it starts from. Owner rule (ticket
# 560 brief): a live run starts from the preset of the phase BEFORE the phase
# it ranks. Retribution's gear presets are P1, P2, P3, Bulwark (phase 3) and
# Pre-raid -- there is no phase-4 preset (vendor/tbc-new-fork/ui/specs/paladin/
# retribution/presets.ts) -- so phase 5 has no previous-phase start gear and
# the gate ranks phase 4 from the P3 preset (session ruling Q-560-desktop-phase).
# The other specs start from the presets the 2026-11-03 phase-4 pass chose by
# the same rule (docs/live-runs/2026-11-03-p45-dps-pass.md). Why these specs
# are gated: ticket 800.
DESKTOP_PHASE = 4


@dataclass(frozen=True)
class GatedRun:
    """One gated spec at one phase: the page and start gear the harness is
    given, and the numbers check (e) expects of the run."""

    page: str
    # (preset_tab, preset) are the pair run-tab-cdp.mjs takes. preset_tab is
    # None for a page with no phase tabs, where the harness must not be given
    # --preset-tab (run-tab-cdp.mjs, "--preset-tab").
    preset_tab: str | None
    preset: str
    expected_eligible: int
    pool_cap: int
    # The worn-gear hand rule's counts, which the pool cells do not apply:
    # expected_eligible is the cell's exclude size less these two
    # (check_desktop_tab_verdict.py pool_count_problems checks it).
    hand_rule_off_hand_only: int
    hand_rule_one_handers: int
    capped_rows: dict[int, int]  # cap -> rows the list pane shows
    # Distinct worn item ids in the eligible pool: an uncapped run sims them
    # and lists none, so it shows expected_eligible - worn_in_pool rows.
    worn_in_pool: int


# The one source for each gated spec's page, start preset and pinned counts;
# data/desktop-gate/README.md points here. Keys are (spec, phase), where spec
# is the fork's spec id (model/engine/types.ts SpecId), which the pool
# cells' names also use ("enh-p4"). Every count is derived or
# measured, never copied from the run it checks; the comment above each entry
# says how. If a run reads another number, explain the filter responsible
# before changing it; a change to the pool rule, the hand rule, the EP order,
# the start preset or the db must re-measure it.
#
# expected_eligible and pool_cap. Since ticket 505 the tab builds each pool at
# run time from the wowsims db (<fork>/ui/features/upgrades/model/
# pool_source.ts, ADR-0038). data/desktop-gate/pool-cells.json pins two sizes
# per gated cell, which packages/core/test/desktop-gate-pool-cells.test.ts
# checks against the fork's pool: include, the whole pool, and exclude, the
# pool less the items that drop only in heroic five-man dungeons. They come
# from the fork's pool_source.cells.fixture.json, removed from the fork on
# 2026-12-13; docs/fork-provenance/data.md names the script that
# measured them. The pool holds the include items, but the Sources
# dialog's "Heroic dungeon" entry starts unticked (model/settings_pool.ts
# DEFAULT_OFF_SOURCE_KEYS), and the eligible count beside Run applies that
# exclusion (hooks/useUpgradesSettings.ts effectiveExcludedSources), which
# leaves the exclude pool. pool_cap is the
# include size, the upper bound with every source ticked. The count then
# applies the worn-gear hand rule the cells do not (hand_rule_off_hand_only
# and hand_rule_one_handers): while the main hand is a two-hander it leaves out
# the off-hand-only items and the one-handed weapons, as a run does
# (model/settings_pool.ts eligibleCount, model/engine/rank-setup.ts). The rule came in with fork commits 213fc11db
# (off-hand) and 5ec8def25 (one-handers). The off-hand and one-hander counts
# come from listing each exclude pool (the fork's testing/db_pool.ts
# dbPoolFor(spec, 4) less the heroic-only items, whose size the cell pins) and reading each weapon's handType
# in db.json. No pool holds a Kael'thas legendary, which the count also leaves
# out (engine/kael-temp.ts). pnpm verify checks pool_cap and expected_eligible
# against the pool cells (check_desktop_tab_verdict.py pool_count_problems,
# ticket 884), and the cells against the fork's pool, so a fork change that
# moves a cell fails verify, not the next hand run.
#
# capped_rows: the measured row count of a capped run, per cap: the rows the
# Upgrades list pane shows. Since fork b71e25086 the cap sims the first N
# candidates in EP order that the player does not wear, plus every worn item
# (model/engine/rank-candidates.ts), and owned rows stay out of the list pane
# (model/results_view.ts paneRows), so a capped run shows N rows whenever the
# eligible pool holds at least N items the player does not wear. Before that
# fork commit a worn item inside the first N took a cap place, so a run showed
# N minus those worn items. Every count below was measured at fork b71e25086
# by the owner's desktop-gate run of 2026-11-07: 40 for each spec.
#
# worn_in_pool: the --full branch of assertion (e) expects expected_eligible -
# worn_in_pool rows (ticket 854). An uncapped run sims every eligible item,
# and the worn ones are owned rows that miss the cutoff, so paneRows leaves
# them out. Chosen over pinning a measured full_rows: the expected count is
# derived from the pinned eligible count, so a pool change that touches no
# worn item (such as fork 690fcdeb5) needs no new uncapped run. Neither the
# harness readback (presetWorn holds names, not pool membership) nor the pool
# cells (sizes only) gives the worn-in-pool count, so it is pinned: each
# value counts the start preset's distinct item ids
# (model/pool_source.presets.fixture.json) that are in the eligible pool
# (the exclude pool less the hand rule), measured at fork
# 1410a775e by a vitest probe in the main checkout (gitignored:
# .scratch/desktop-gate/worn-in-pool-probe/). The owner's uncapped runs of
# 2026-11-07 at fork c9bb0acd3 agree for the two specs run: enh 1024 rows of
# 1039, rogue 809 of 826 (ticket 854). A change to a start preset or to which
# worn items the pool holds must re-measure it.
GATED: dict[tuple[str, int], GatedRun] = {
    # Pool: cell "ret-p4", exclude 1116, include 1173. The 1116 is
    # 1121 - 7 + 4 - 2: the current db.json replaced the old Hallow's End item
    # ids (docs/fork-provenance/data.md quotes the list), and fork 690fcdeb5 (ticket 753)
    # keeps one id of each db.json twin, which drops 28379 and 28380 from
    # every cell. "P3" wears 32332 Torch of the Damned, a two-hander: 1116 -
    # 30 off-hand-only (fork 213fc11db) - 74 one-handers (fork 5ec8def25) =
    # 1012.
    # Rows at cap 40: the pane shows 40, so none of the 16 worn items is inside
    # the first 40. Measured on the desktop binary at fork f06772929, on the
    # run-time pool (ticket 505), and the committed golden
    # data/desktop-gate/golden-ret-p4-cap40.json, recorded at the same fork
    # (`forkCommit`), holds 40 rows (`rowCount`).
    ("ret", 4): GatedRun(
        page="/tbc/paladin/retribution/",
        preset_tab="Phase 3",
        preset="P3",
        expected_eligible=1012,
        pool_cap=1173,
        hand_rule_off_hand_only=30,
        hand_rule_one_handers=74,
        capped_rows={40: 40},
        worn_in_pool=15,  # of 16 worn ids; 27484 Libram of Avengement is not in the pool
    ),
    # Mage's phase-3 tab also has "Arcane - Sword"; the staff is kept because a
    # worn two-hander is what makes the tab hold out a caster's off-hand items
    # and one-handers (ticket 700).
    # Pool: cell "mage-p4", exclude 608, include 638 (2 fewer each since
    # fork 690fcdeb5, as ret's). "Arcane - Staff" wears 32374 Zhar'doom,
    # Greatstaff of the Devourer, a two-hander: 608 - 31 off-hand-only - 63
    # one-handers = 514.
    # Rows at cap 40: 40, measured on the desktop binary at fork b71e25086 on
    # 2026-11-07 (rowCount=40, eligibleCount=516). At fork b603564ee it was 38
    # (2026-11-06, ticket 800): 2 of the 16 worn items were inside the first
    # 40 and took cap places.
    ("mage", 4): GatedRun(
        page="/tbc/mage/dps/",
        preset_tab="Phase 3",
        preset="Arcane - Staff",
        expected_eligible=514,
        pool_cap=638,
        hand_rule_off_hand_only=31,
        hand_rule_one_handers=63,
        capped_rows={40: 40},
        worn_in_pool=16,  # all 16 worn ids
    ),
    # Pool: cell "rogue-p4", exclude 824, include 865 (2 fewer each since
    # fork 690fcdeb5, as ret's). "P3 Swords" wears 32837 and 32838 Warglaive
    # of Azzinoth in the two hands, so the hand rule removes nothing: 824.
    # Rows at cap 40: 40, measured as mage's at fork b71e25086 (rowCount=40,
    # eligibleCount=826). At fork b603564ee it was 33: 7 of the 17 worn items
    # were inside the first 40.
    ("rogue", 4): GatedRun(
        page="/tbc/rogue/dps/",
        preset_tab=None,
        preset="P3 Swords",
        expected_eligible=824,
        pool_cap=865,
        hand_rule_off_hand_only=0,
        hand_rule_one_handers=0,
        capped_rows={40: 40},
        worn_in_pool=17,  # all 17 worn ids
    ),
    # Pool: cell "enh-p4", exclude 1037, include 1090 (2 fewer each since
    # fork 690fcdeb5, as ret's). "P3 Preset" wears two 32262 Syphon of the
    # Nathrezim, one-handers: 1037.
    # Rows at cap 40, measured as mage's: of 16 distinct worn ids (32262 is
    # worn in both hands, and the cap keeps worn items by id, rank-candidates.ts
    # equippedIds), the pane shows 40 at fork b603564ee, so none is inside;
    # every row was a main-hand weapon and a loss (tickets 820, 821). At fork
    # 6cc79f742, which counts weapon damage, the owner's run of 2026-11-07
    # showed 39: the order put the worn trinket 29383 Bloodlust Brooch at
    # place 29 (it scores above the worn Dragonspine Trophy in the other
    # trinket slot) and it took a cap place. Fork b71e25086 keeps worn items
    # out of the cap's count; the owner's run at b71e25086 on 2026-11-07
    # showed 40 and passed (a)-(f).
    ("enh", 4): GatedRun(
        page="/tbc/shaman/enhancement/",
        preset_tab=None,
        preset="P3 Preset",
        expected_eligible=1037,
        pool_cap=1090,
        hand_rule_off_hand_only=0,
        hand_rule_one_handers=0,
        capped_rows={40: 40},
        worn_in_pool=15,  # of 16 worn ids; 27815 Totem of the Astral Winds is not in the pool
    ),
}

# Tolerances (plan §Approach; out of scope to edit these in response to a
# failure -- a failure is a finding and a ticket).
K_DPS = 12.0  # T2: per-row |d_screened - d_loop| bound for rows 9..N
T3_DPS = 0.3  # T3: shared-route (top-8) agreement, server determinism
T4_MEDIAN_DPS = 3.4  # T4: |median(d_screened - d_loop)| (committed cutoff bar)

# binary_dist strip list (plan C4): these dist files are NOT served by the
# embedded binary, so the byte check skips them.
BYTES_SKIP = {
    "lib.wasm",
    "lib.wasm.gz",
    "assets/database/db.bin",
    "assets/database/leftover_db.bin",
}
BYTES_SKIP_PREFIX = ("assets/db_inputs/",)
# `.dirstamp` files are make's own directory-freshness markers (step 6, D5),
# not web assets; the embedded server 404s them by design, like the strip list.
BYTES_SKIP_SUFFIX = (".dirstamp",)


def eprint(*a: object) -> None:
    print(*a, file=sys.stderr)


def refuse_old_node() -> None:
    """The harness uses Node 22's global WebSocket/fetch (plan C24)."""
    try:
        out = subprocess.run(
            ["node", "--version"], capture_output=True, text=True, check=False
        ).stdout.strip()
    except OSError as exc:
        eprint(f"{CHECK_NAME}: node not found: {exc}")
        raise SystemExit(2)
    major = 0
    if out.startswith("v"):
        try:
            major = int(out[1:].split(".")[0])
        except ValueError:
            major = 0
    if major < 22:
        eprint(f"{CHECK_NAME}: needs Node >= 22 (found {out or 'unknown'}).")
        raise SystemExit(2)


def http_get(url: str, binary: bool = False):
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
        data = resp.read()
        return (resp.status, data if binary else data.decode("utf-8", "replace"))


def port_held(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


BUNDLE_STEPS = [
    ["node", "node_modules/typescript/bin/tsc", "--noEmit"],
    # make runs `npx tsx`, whose IPC pipe the agent sandbox refuses (`listen
    # EPERM`, ticket 860); tsx's loader runs the same script without it.
    ["node", "--import", "tsx", "vite.build-workers.mts"],
    ["npx", "vite", "build"],
]


def build_user_bundle() -> None:
    """Build dist/tbc's bundle as make's bundle rule does, when make would
    rebuild it, then touch the stamp so make keeps it. The fixture flag is
    dropped from the environment, so the packaged app never carries the
    layout harness's fixture loader. The bundle's generated inputs come
    first: made after the bundle, they would send make back into its own
    bundle rule."""
    rc = subprocess.run(
        ["make", "-C", str(FORK_ROOT), "proto", "go-to-ts"],
        check=False, env=go_env.go_build_env(),
    ).returncode
    if rc != 0:
        eprint(f"{CHECK_NAME}: make proto go-to-ts failed (rc {rc}).")
        raise SystemExit(2)
    stale = subprocess.run(
        ["make", "-q", "-C", str(FORK_ROOT), "dist/tbc/bundle/.dirstamp"],
        check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode != 0
    if not stale:
        return
    env = {k: v for k, v in os.environ.items() if k != "VITE_TBC_TAB_FIXTURES"}
    # The worker build writes into dist/tbc, which make's asset rules create
    # before its bundle rule runs; on a fresh checkout this runs first.
    DIST.mkdir(parents=True, exist_ok=True)
    for step in BUNDLE_STEPS:
        eprint(f"{CHECK_NAME}: building the user bundle ({' '.join(step)})...")
        rc = subprocess.run(step, check=False, cwd=str(FORK_ROOT), env=env).returncode
        if rc != 0:
            eprint(f"{CHECK_NAME}: {' '.join(step)} failed (rc {rc}).")
            raise SystemExit(2)
    BUNDLE_STAMP.parent.mkdir(parents=True, exist_ok=True)
    BUNDLE_STAMP.touch()


def build() -> None:
    build_user_bundle()
    eprint(f"{CHECK_NAME}: building (make wowsimtbc)...")
    rc = subprocess.run(
        ["make", "-C", str(FORK_ROOT), "wowsimtbc"],
        check=False,
        env=go_env.go_build_env(),
    ).returncode
    if rc != 0:
        eprint(f"{CHECK_NAME}: make wowsimtbc failed (rc {rc}).")
        raise SystemExit(2)


def server_exe() -> Path:
    exe = FORK_ROOT / ("wowsimtbc.exe" if sys.platform == "win32" else "wowsimtbc")
    if not exe.is_file():
        eprint(f"{CHECK_NAME}: {exe} is absent -- build first (drop --no-build).")
        raise SystemExit(2)
    return exe


def start_server(serve_args: list[str]) -> subprocess.Popen:
    if port_held(PORT):
        eprint(
            f"{CHECK_NAME}: port {PORT} is already held. Stop the stray "
            "wowsimtbc.exe first (the embedded server must own 3333)."
        )
        raise SystemExit(2)
    exe = server_exe()
    args = [str(exe), "--launch=false", f"--host=:{PORT}", *serve_args]
    proc = subprocess.Popen(  # noqa: S603
        args,
        cwd=str(FORK_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 30
    while time.time() < deadline:
        if proc.poll() is not None:
            eprint(f"{CHECK_NAME}: server exited early (rc {proc.returncode}).")
            raise SystemExit(2)
        try:
            status, _ = http_get(f"{ORIGIN}/tbc/paladin/retribution/")
            if status == 200:
                return proc
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.3)
    proc.kill()
    eprint(f"{CHECK_NAME}: server did not answer on {PORT} within 30s.")
    raise SystemExit(2)


def gated_specs(phase: int) -> list[str]:
    return [spec for spec, gated_phase in GATED if gated_phase == phase]


def harness_args(out_path: Path, candidates: int, spec: str, phase: int) -> list[str] | None:
    """The harness command for one spec, or None when the spec has no GATED
    entry at this phase."""
    run = GATED.get((spec, phase))
    if run is None:
        return None
    tab_args = [] if run.preset_tab is None else ["--preset-tab", run.preset_tab]
    return [
        "node",
        str(HARNESS),
        "--origin",
        ORIGIN,
        "--page",
        run.page,
        "--phase",
        str(phase),
        *tab_args,
        "--preset",
        run.preset,
        "--candidates",
        str(candidates),
        "--out",
        str(out_path),
    ]


class HarnessFailed(Exception):
    """The harness gave no readback to judge for one spec."""


def run_harness(out_path: Path, candidates: int, spec: str, phase: int) -> dict:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    args = harness_args(out_path, candidates, spec, phase)
    if args is None:
        raise HarnessFailed(
            f"no GATED entry for {spec} phase {phase} -- the gate runs only "
            "where one is.")
    # Delete any prior readback first: the harness writes --out only on a clean
    # finish, so a crash before that write would otherwise leave a stale passing
    # JSON on this fixed gitignored path and we would judge the old run.
    out_path.unlink(missing_ok=True)
    proc = subprocess.run(args, check=False)  # harness measures; we judge the JSON
    if proc.returncode != 0:
        raise HarnessFailed(
            f"harness exited {proc.returncode} (no clean run to judge).")
    if not out_path.is_file():
        raise HarnessFailed(f"harness wrote no JSON at {out_path}.")
    try:
        return json.loads(out_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise HarnessFailed(f"harness JSON at {out_path} does not parse: {e}.")


# --- T1-T4 comparison -------------------------------------------------------

def _row_key(row: dict) -> tuple:
    return (row.get("item"), row.get("slot"))


def _keyed(readback: dict) -> tuple[dict, bool]:
    """Map (item, slot) -> row. Returns (map, had_duplicates); on a duplicate
    key the map keys on (item, slot, source) instead (plan step 5 T1 note)."""
    rows = readback.get("rows", [])
    seen: dict = {}
    dup = False
    for r in rows:
        k = _row_key(r)
        if k in seen:
            dup = True
            break
        seen[k] = r
    if not dup:
        return seen, False
    keyed = {}
    for r in rows:
        keyed[(r.get("item"), r.get("slot"), r.get("source"))] = r
    return keyed, True


def _top8_above_keys(readback: dict) -> set:
    """The (item, slot) of rows above the cutoff, top 8 by |dps| descending --
    the rows replicateTopItems re-prices identically in both runs (plan C29)."""
    above = [r for r in readback.get("rows", []) if not r.get("belowCutoff")]
    above.sort(key=lambda r: abs(r.get("dps") or 0.0), reverse=True)
    return {_row_key(r) for r in above[:8]}


def compare_readbacks(a: dict, b: dict, cross_transport: bool = False) -> dict:
    """T1-T4 between a screened run `a` and an unscreened/loop run `b` on the
    same binary and transport (plan §Approach). Returns a result dict with per-
    check pass/fail and the recorded extras. When cross_transport is set (the
    two runs are on different compilations, e.g. embedded vs WASM), T3 is
    reported but not asserted."""
    ka, dup_a = _keyed(a)
    kb, dup_b = _keyed(b)
    result: dict = {"dupKeys": bool(dup_a or dup_b)}

    # T1: identical key sets.
    result["T1"] = set(ka.keys()) == set(kb.keys())
    result["T1_onlyA"] = sorted(str(k) for k in (set(ka) - set(kb)))[:20]
    result["T1_onlyB"] = sorted(str(k) for k in (set(kb) - set(ka)))[:20]

    top8a = _top8_above_keys(a)
    top8b = _top8_above_keys(b)
    both_top8 = top8a & top8b
    common = set(ka) & set(kb)

    diffs = []  # all rows in both
    diffs_9n = []  # rows outside top-8 of both (rows 9..N) -- T2
    diffs_top8 = []  # rows top-8-above in both -- T3
    for k in common:
        da = ka[k].get("dps")
        db = kb[k].get("dps")
        if da is None or db is None:
            continue
        d = da - db
        diffs.append(d)
        if k in both_top8:
            diffs_top8.append(d)
        else:
            diffs_9n.append(d)

    # T2: rows 9..N within K.
    t2_max = max((abs(d) for d in diffs_9n), default=0.0)
    result["T2"] = t2_max <= K_DPS
    result["T2_max"] = round(t2_max, 4)
    result["T2_rowsCompared"] = len(diffs_9n)

    # T3: top-8-above rows within 0.3 (server determinism). Not asserted cross-
    # transport (different compilations).
    t3_max = max((abs(d) for d in diffs_top8), default=0.0)
    result["T3_max"] = round(t3_max, 4)
    result["T3_rowsCompared"] = len(diffs_top8)
    result["T3"] = (t3_max <= T3_DPS)
    result["T3_asserted"] = not cross_transport

    # T4: |median| over all rows within the cutoff bar.
    t4_median = statistics.median(diffs) if diffs else 0.0
    result["T4"] = abs(t4_median) <= T4_MEDIAN_DPS
    result["T4_median"] = round(t4_median, 4)

    # Recorded, not asserted.
    result["maxPerRowDiff"] = round(max((abs(d) for d in diffs), default=0.0), 4)
    above_a = {_row_key(r) for r in a.get("rows", []) if not r.get("belowCutoff")}
    above_b = {_row_key(r) for r in b.get("rows", []) if not r.get("belowCutoff")}
    result["aboveCutoffSymDiff"] = len(above_a ^ above_b)
    result["baselineDpsDiff"] = round(
        abs((a.get("baselineDps") or 0.0) - (b.get("baselineDps") or 0.0)), 4
    )
    return result


def _passed(res: dict, cross_transport: bool) -> bool:
    ok = res["T1"] and res["T2"] and res["T4"]
    if res["T3_asserted"] and not cross_transport:
        ok = ok and res["T3"]
    return ok


def print_compare(res: dict, cross_transport: bool) -> None:
    print(f"  T1 key sets identical: {'pass' if res['T1'] else 'FAIL'} "
          f"(limit: a top-8 membership shift leaves the key set intact, C29)")
    if not res["T1"]:
        print(f"     onlyA={res['T1_onlyA']}")
        print(f"     onlyB={res['T1_onlyB']}")
    print(f"  T2 rows 9..N |d|<=%.1f: %s (max=%s over %d rows; d = a - b; "
          "rows 1..8 are re-priced identically by replicateTopItems and "
          "are covered by T3 only)" % (K_DPS, "pass" if res["T2"] else "FAIL",
                                       res["T2_max"], res["T2_rowsCompared"]))
    t3state = "pass" if res["T3"] else "FAIL"
    if cross_transport or not res["T3_asserted"]:
        t3state = f"reported ({t3state}, not asserted cross-transport)"
    print(f"  T3 top-8 |d|<=%.1f: %s (max=%s over %d rows; server determinism, "
          "the only check on rows 1..8)" % (T3_DPS, t3state, res["T3_max"],
                                            res["T3_rowsCompared"]))
    print(f"  T4 |median|<=%.1f: %s (median=%s over all rows; the uniform-offset "
          "bug class, C33)" % (T4_MEDIAN_DPS, "pass" if res["T4"] else "FAIL",
                               res["T4_median"]))
    print(f"  recorded: maxPerRowDiff={res['maxPerRowDiff']} "
          f"aboveCutoffSymDiff={res['aboveCutoffSymDiff']} "
          f"baselineDpsDiff={res['baselineDpsDiff']}")


# --- golden readback (h) ----------------------------------------------------

def fork_head() -> str:
    """The fork clone's HEAD, or "unknown" -- provenance, never an assertion."""
    try:
        out = subprocess.run(
            ["git", "-C", str(FORK_ROOT), "rev-parse", "HEAD"],
            check=False, capture_output=True, text=True, timeout=30,
        )
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def print_golden_diff(rb: dict, golden: dict) -> None:
    """Diagnostic for a golden mismatch. Reuses compare_readbacks (T1-T4) rather
    than writing a second comparator, then names the differing rows."""
    print_compare(compare_readbacks(rb, golden, cross_transport=False),
                  cross_transport=False)

    def key(row: dict) -> tuple:
        return (row.get("item"), row.get("slot"))

    g_by_key = {key(r): r for r in golden.get("rows", [])}
    shown = 0
    for row in rb.get("rows", []):
        g = g_by_key.get(key(row))
        if g is not None and g == row:
            continue
        if shown >= 20:
            print("     ... (further differing rows not shown)")
            break
        gd = g.get("dps") if g else "(absent from golden)"
        print(f"     rank {row.get('rank')} {row.get('item')} "
              f"[{row.get('slot')}] golden {gd} -> run {row.get('dps')} "
              f"belowCutoff={row.get('belowCutoff')}")
        shown += 1

    print(f"     golden forkCommit={golden.get('forkCommit')} "
          f"cpuCount={golden.get('cpuCount')} vs current "
          f"forkCommit={fork_head()} cpuCount={os.cpu_count()}")


def check_golden(rb: dict, spec: str, phase: int, candidates: int) -> int:
    """Check (h). Returns 0 pass, 1 mismatch, 2 no golden to compare against."""
    path = golden_path(spec, phase, candidates)
    if not path.is_file():
        rel = path.relative_to(ROOT).as_posix()
        print(f"  (h) FAIL: no golden at {rel}. Run \"pnpm desktop-gate:check "
              f"--spec {spec} --update-golden\" once, read "
              "data/desktop-gate/README.md, and commit the file.")
        return 2
    golden = json.loads(path.read_text(encoding="utf-8"))
    if all(rb.get(f) == golden.get(f) for f in GOLDEN_FIELDS):
        print(f"  (h) pass: rows, aboveCutoffItems and baselineDps match "
              f"{path.relative_to(ROOT).as_posix()}")
        return 0
    differing = [f for f in GOLDEN_FIELDS if rb.get(f) != golden.get(f)]
    print(f"  (h) FAIL: run differs from "
          f"{path.relative_to(ROOT).as_posix()} on {', '.join(differing)}.")
    print_golden_diff(rb, golden)
    return 1


def write_golden(rb: dict, spec: str, phase: int, candidates: int) -> None:
    path = golden_path(spec, phase, candidates)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        existing = json.loads(path.read_text(encoding="utf-8"))
        if all(rb.get(f) == existing.get(f) for f in GOLDEN_FIELDS):
            print(f"{CHECK_NAME}: golden unchanged on the three compared "
                  "fields; rewriting provenance only.")
        else:
            print(f"{CHECK_NAME}: the golden is about to CHANGE. The diff:")
            print_golden_diff(rb, existing)
    doc = {
        "_note": golden_note(spec, phase, candidates, GATED[(spec, phase)].preset),
        "recordedAt": rb.get("recordedAt"),
        "forkCommit": fork_head(),
        "cpuCount": os.cpu_count(),
        "candidatesRequested": rb.get("candidatesRequested"),
        "spec": spec,
        "phase": phase,
        "elapsedS": rb.get("elapsedS"),
        "rows": rb.get("rows"),
        "aboveCutoffItems": rb.get("aboveCutoffItems"),
        "baselineDps": rb.get("baselineDps"),
        "rowCount": rb.get("rowCount"),
        "aboveCutoff": rb.get("aboveCutoff"),
    }
    path.write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8", newline="\n",
    )
    rel = path.relative_to(ROOT).as_posix()
    print(f"{CHECK_NAME}: golden written to {rel} — commit it with the reason "
          "the output changed in the commit body. A red gate is a finding, not "
          "a prompt to regenerate.")


# --- Q1 byte comparison -----------------------------------------------------

def bytes_check(origin: str) -> int:
    if not DIST.is_dir():
        eprint(f"{CHECK_NAME}: {DIST} absent -- build first.")
        return 2
    compared = 0
    mismatches: list[str] = []
    net_worker = DIST / "net_worker.js"
    net_worker_bytes = net_worker.read_bytes() if net_worker.is_file() else None
    for path in sorted(DIST.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(DIST).as_posix()
        if (
            rel in BYTES_SKIP
            or rel.startswith(BYTES_SKIP_PREFIX)
            or rel.endswith(BYTES_SKIP_SUFFIX)
        ):
            continue
        try:
            _, served = http_get(f"{origin}/tbc/{rel}", binary=True)
        except (urllib.error.URLError, OSError) as exc:
            mismatches.append(f"{rel}: not served ({exc})")
            continue
        if rel == "sim_worker.js":
            # The embedded server rewrites sim_worker.js to net_worker.js: it
            # must DIFFER from dist and EQUAL net_worker.js (plan C2, step 6).
            if served == path.read_bytes():
                mismatches.append("sim_worker.js: served body equals dist "
                                  "(rewrite to net_worker.js did not happen)")
            elif net_worker_bytes is not None and served != net_worker_bytes:
                mismatches.append("sim_worker.js: served body != net_worker.js")
            compared += 1
            continue
        if served != path.read_bytes():
            mismatches.append(rel)
        compared += 1
    if mismatches:
        eprint(f"{CHECK_NAME}: {compared} files compared, "
               f"{len(mismatches)} mismatches:")
        for m in mismatches[:50]:
            eprint(f"  {m}")
        return 1
    print(f"{CHECK_NAME}: {compared} files compared, 0 mismatches (Q1 bundle "
          "intact; sim_worker.js rewritten to net_worker.js).")
    return 0


def gate_passed(bytes_rc: int, gate_ok: bool, golden_rc: int) -> bool:
    # A mismatch means the harness ran a bundle other than dist/tbc, so
    # (a)-(h) passing says nothing about the fork commit (ticket 627).
    return bytes_rc == 0 and gate_ok and golden_rc == 0


VERDICT_WORDS = ("PASS", "FAIL", "COULD NOT RUN")  # indexed by exit code


def overall_rc(spec_rcs: list[int]) -> int:
    """One exit code for every spec run: 2 when any could not run, since a
    spec nobody judged must not read as a pass or a plain failure."""
    if 2 in spec_rcs:
        return 2
    return 1 if any(spec_rcs) else 0


def golden_refusal(bytes_rc: int, gate_ok: bool) -> str | None:
    """Why --update-golden must not write, or None when it may."""
    if bytes_rc != 0:
        return "the served bundle differs from dist/tbc (byte check above)."
    if not gate_ok:
        return "(a)-(f) did not all pass."
    return None


# --- assertions -------------------------------------------------------------

def assert_gate(rb: dict, candidates: int, spec: str, phase: int) -> tuple[bool, dict]:
    """Assert (a)-(f) against a readback. Returns (all_ok, per-check dict)."""
    checks: dict = {}

    def mark(name: str, ok: bool, line: str) -> None:
        checks[name] = ok
        print(f"  ({name}) {'pass' if ok else 'FAIL'}: {line}")

    sw = rb.get("servedWorker", {})
    mark("a", sw.get("wasmRefs") == 0 and sw.get("readyFalse") == 1,
         f"served worker wasmRefs={sw.get('wasmRefs')} readyFalse="
         f"{sw.get('readyFalse')} (S3)")
    mark("b", rb.get("runner") == "WorkerPoolSimRunner",
         f"runner={rb.get('runner')} (S1)")
    bulk = rb.get("requests", {}).get("bulkSimAsync", 0)
    raid = rb.get("requests", {}).get("raidSimAsync", 0)
    wsa = rb.get("workerSessionsAttached", 0)
    pool = rb.get("poolSize")
    c_ok = bulk == 0 and raid >= 1 and wsa > 0
    mark("c", c_ok,
         f"bulkSimAsync 200s={bulk} raidSimAsync 200s={raid} "
         f"workerSessionsAttached={wsa} poolSize={pool} "
         "(S2: the desktop binary must send no bulk request and at least one "
         "native raid sim over the worker sessions; workerSessionsAttached==0 "
         "would be an observer-not-attached harness fault, not a pass)")
    done = rb.get("done") and not rb.get("runTimedOut")
    mark("d", bool(done),
         f"done={rb.get('done')} runTimedOut={rb.get('runTimedOut')}")

    eligible = rb.get("eligibleCount")
    run = GATED.get((spec, phase))
    expected = run.expected_eligible if run else None
    cap = run.pool_cap if run else None
    requested = rb.get("candidatesRequested") or 0
    # Worn items are simmed but not listed: a capped run lands its pinned
    # capped_rows, the cap itself, since worn items take no cap place (fork
    # b71e25086); an uncapped run lands every eligible item but the worn ones
    # (ticket 854).
    if run is None:
        expected_rows = None
    elif requested > 0:
        expected_rows = run.capped_rows.get(requested)
    else:
        expected_rows = run.expected_eligible - run.worn_in_pool
    # An unpinned spec/phase fails (e): a gate that passed on numbers nobody
    # measured would hide a pool change.
    e_ok = (expected_rows is not None and rb.get("rowCount") == expected_rows
            and expected is not None and cap is not None
            and eligible == expected and eligible <= cap)
    mark("e", e_ok,
         f"rowCount={rb.get('rowCount')} expected={expected_rows or 'unpinned'} "
         f"eligibleCount={eligible} expected_eligible={expected or 'unpinned'} "
         f"cap={cap or 'unpinned'} "
         f"worn_in_pool={run.worn_in_pool if run else 'unpinned'} "
         "(uncapped expects expected_eligible - worn_in_pool rows)")

    mark("f", not rb.get("panicHit"), f"panicHit={rb.get('panicHit')}")

    return all(checks.values()), checks


Harness = Callable[[Path, int, str, int], dict]


def last_run_path(spec: str) -> Path:
    return SCRATCH / f"last-run-{spec}.json"


def check_spec(spec: str, phase: int, candidates: int, bytes_rc: int,
               update_golden: bool, harness: Harness = run_harness,
               facts: dict | None = None) -> int:
    """Run and judge one spec: 0 pass, 1 fail, 2 could not run (the harness
    gave no readback, or (h) found no golden). `harness` is the seam the
    verdict checks replace with a stand-in. `facts` (run_facts) is stamped on
    the saved readback as `gateRun`, which --accept-last checks."""
    started = time.monotonic()
    print(f"{CHECK_NAME}: {spec}: running harness (candidates={candidates})...")
    out = last_run_path(spec)
    try:
        rb = harness(out, candidates, spec, phase)
    except HarnessFailed as exc:
        print(f"{CHECK_NAME}: {spec}: could not run -- {exc}")
        return 2
    if facts is not None:
        rb = {**rb, "gateRun": {**facts, "bytesRc": bytes_rc, "phase": phase,
                                "candidates": candidates}}
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rb, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8", newline="\n")
    print(f"{CHECK_NAME}: {spec}: assertions:")
    gate_ok, _ = assert_gate(rb, candidates, spec, phase)

    # --update-golden: the byte check and (a)-(f) gate the write, which
    # stops a served bundle that is not dist, or a *broken* run
    # (timeout, panic, wrong worker, wrong row count) from becoming a
    # golden. It does NOT stop a ranking regression -- that preserves shape
    # and passes (a)-(f). Value-level correctness rests on the developer
    # reading the diff printed above.
    if update_golden:
        refusal = golden_refusal(bytes_rc, gate_ok)
        if refusal:
            print(f"{CHECK_NAME}: {spec}: refusing to write a golden -- {refusal}")
            rc = 1
        else:
            write_golden(rb, spec, phase, candidates)
            rc = 0
    else:
        if candidates == 0:
            print("  (h) skipped: no golden for an uncapped run")
            golden_rc = 0
        elif not gate_ok:
            print("  (h) skipped -- (a)-(f) did not all pass.")
            golden_rc = 0
        else:
            golden_rc = check_golden(rb, spec, phase, candidates)
        if golden_rc == 2:
            print(f"{CHECK_NAME}: {spec}: could not run (h).")
            rc = 2
        else:
            rc = 0 if gate_passed(bytes_rc, gate_ok, golden_rc) else 1
    print(f"{CHECK_NAME}: {spec}: wall {time.monotonic() - started:.0f} s.")
    return rc


def check_specs(specs: list[str], phase: int, candidates: int, bytes_rc: int,
                update_golden: bool, harness: Harness = run_harness,
                facts: dict | None = None) -> dict[str, int]:
    """Each spec's exit code, in run order. One spec that could not run does
    not stop the next: every spec gets a verdict and overall_rc decides."""
    return {
        spec: check_spec(spec, phase, candidates, bytes_rc, update_golden,
                         harness, facts)
        for spec in specs
    }


# --- --accept-last and the desktop lock -------------------------------------

def fork_clean() -> bool:
    """Whether `git status` shows the fork clone no change and no untracked
    file; False when git cannot say."""
    try:
        out = subprocess.run(
            ["git", "-C", str(FORK_ROOT), "status", "--porcelain"],
            check=False, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == ""


def run_facts(built: bool, serve_args: list[str]) -> dict:
    """What a run is, recorded before it builds: the fork commit and whether
    its tree is clean, whether the binary was built, and the server flags."""
    return {"forkCommit": fork_head(), "forkClean": fork_clean(),
            "built": built, "serveArgs": serve_args}


def accept_refusal(run: dict | None, head: str, clean: bool, phase: int,
                   candidates: int) -> str | None:
    """Why --accept-last must not write a golden from a run with provenance
    `run`, or None when it may: the run must be one a default run at this
    clean fork HEAD would have made."""
    if not run:
        return ("the last run recorded no provenance; run pnpm "
                "desktop-gate:check again.")
    if candidates == 0:
        return "an uncapped run has no golden."
    if (run.get("phase"), run.get("candidates")) != (phase, candidates):
        return (f"the last run was phase {run.get('phase')} cap "
                f"{run.get('candidates')}, not phase {phase} cap {candidates}.")
    if not run.get("built"):
        return "the last run used --no-build, so its binary may not be this commit's."
    if run.get("serveArgs"):
        return f"the last run passed --serve-args {' '.join(run['serveArgs'])}."
    if head == "unknown" or run.get("forkCommit") != head:
        return (f"the last run was at fork {run.get('forkCommit')}; the fork "
                f"is at {head}.")
    if not run.get("forkClean"):
        return "the fork had uncommitted changes when the last run started."
    if not clean:
        return "the fork has uncommitted changes now."
    return golden_refusal(run.get("bytesRc", 1), True)


def accept_last(spec: str, phase: int, candidates: int) -> int:
    """Write `spec`'s golden from its last recorded run: 0 written, 1
    refused, 2 no last run to read."""
    path = last_run_path(spec)
    try:
        rb = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{CHECK_NAME}: {spec}: no last run to accept -- {exc}")
        return 2
    refusal = accept_refusal(rb.get("gateRun"), fork_head(), fork_clean(),
                             phase, candidates)
    if refusal is None:
        print(f"{CHECK_NAME}: {spec}: assertions on the last run:")
        gate_ok, _ = assert_gate(rb, candidates, spec, phase)
        refusal = golden_refusal(0, gate_ok)
    if refusal:
        print(f"{CHECK_NAME}: {spec}: refusing to write a golden -- {refusal}")
        return 1
    write_golden(rb, spec, phase, candidates)
    return 0


def goldens_digest(specs: list[str], phase: int, candidates: int) -> str:
    """sha256 over each gated spec's golden, its repo-relative name and bytes."""
    h = hashlib.sha256()
    for spec in sorted(specs):
        path = golden_path(spec, phase, candidates)
        name = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
        h.update(name.encode() + b"\0" + path.read_bytes() + b"\0")
    return h.hexdigest()


def lock_due(args: argparse.Namespace, rc: int, facts: dict, head_now: str) -> bool:
    """Whether this run may write DESKTOP_LOCK: a green default run of every
    gated spec on a binary built from a clean fork that did not move."""
    return (rc == 0 and args.spec is None and not args.full
            and not args.update_golden and not args.accept_last
            and not args.serve_args and args.build
            and args.candidates == DEFAULT_CANDIDATES
            and args.phase == DESKTOP_PHASE
            and facts["forkClean"] and facts["forkCommit"] != "unknown"
            and facts["forkCommit"] == head_now)


def write_desktop_lock(specs: list[str], head: str) -> None:
    doc = {
        "forkCommit": head,
        "goldensDigest": goldens_digest(specs, DESKTOP_PHASE, DEFAULT_CANDIDATES),
        "specs": specs,
        "cpuCount": os.cpu_count(),
        "passedAt": datetime.datetime.now(datetime.timezone.utc)
        .isoformat(timespec="seconds"),
        "_comment": (
            "Written by scripts/check_desktop_tab.py after a green default run "
            "(every gated spec, built, clean fork): forkCommit is the last fork "
            "commit the desktop gate passed at, and goldensDigest is "
            "goldens_digest over the goldens it passed against. After a red "
            "run, the gate prints whether this commit passed with today's "
            "goldens. Commit it with the re-pin, as the layout lock is."
        ),
    }
    DESKTOP_LOCK.parent.mkdir(parents=True, exist_ok=True)
    DESKTOP_LOCK.write_text(json.dumps(doc, indent=2) + "\n",
                            encoding="utf-8", newline="\n")
    print(f"{CHECK_NAME}: recorded the pass in "
          f"{DESKTOP_LOCK.relative_to(ROOT).as_posix()} -- commit it.")


def last_pass_line(lock: dict | None, digest: str) -> str:
    """One line on the last recorded pass, printed after a red run."""
    if not lock:
        return f"{CHECK_NAME}: no record of a full pass ({DESKTOP_LOCK.name} absent)."
    same = "these goldens" if lock.get("goldensDigest") == digest else "other goldens"
    return (f"{CHECK_NAME}: last full pass: fork {lock.get('forkCommit')} at "
            f"{lock.get('passedAt')} with {same}.")


def read_desktop_lock() -> dict | None:
    try:
        return json.loads(DESKTOP_LOCK.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


DEFAULT_CANDIDATES = 40


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", dest="build", action="store_true", default=True)
    ap.add_argument("--no-build", dest="build", action="store_false")
    ap.add_argument("--full", action="store_true", help="uncapped run")
    ap.add_argument("--candidates", type=int, default=DEFAULT_CANDIDATES)
    ap.add_argument("--serve-args", default="")
    ap.add_argument("--update-golden", action="store_true",
                    help="rewrite the committed golden readback (deliberate act "
                         "-- see data/desktop-gate/README.md)")
    ap.add_argument("--accept-last", action="store_true",
                    help="write each spec's golden from its last run, which "
                         "printed the diff (see data/desktop-gate/README.md)")
    ap.add_argument("--bytes-only", action="store_true")
    ap.add_argument("--origin", default=ORIGIN)
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"))
    ap.add_argument("--cross-transport", action="store_true")
    ap.add_argument("--spec", default=None,
                    help="one spec id (default: every spec in GATED at --phase)")
    ap.add_argument("--phase", type=int, default=DESKTOP_PHASE)
    return ap


def main() -> int:
    args = parser().parse_args()

    # --compare: no server, no node -- just T1-T4 on two JSONs.
    if args.compare:
        a = json.loads(Path(args.compare[0]).read_text(encoding="utf-8"))
        b = json.loads(Path(args.compare[1]).read_text(encoding="utf-8"))
        res = compare_readbacks(a, b, cross_transport=args.cross_transport)
        print(f"{CHECK_NAME}: compare {Path(args.compare[0]).name} (a) "
              f"vs {Path(args.compare[1]).name} (b):")
        print_compare(res, args.cross_transport)
        ok = _passed(res, args.cross_transport)
        return 0 if ok else 1

    specs = [args.spec] if args.spec else gated_specs(args.phase)
    if not specs:
        eprint(f"{CHECK_NAME}: no spec has a GATED entry at phase {args.phase}.")
        return 2

    if args.accept_last:
        candidates = 0 if args.full else args.candidates
        rcs = {spec: accept_last(spec, args.phase, candidates) for spec in specs}
        rc = overall_rc(list(rcs.values()))
        verdicts = ", ".join(f"{spec} {['written', 'refused', 'no run'][r]}"
                             for spec, r in rcs.items())
        print(f"{CHECK_NAME}: accept-last: {verdicts}.")
        return rc

    refuse_old_node()

    # --bytes-only: byte check against a running origin (no build, no run).
    if args.bytes_only:
        return bytes_check(args.origin)

    serve_args = args.serve_args.split() if args.serve_args else []
    facts = run_facts(args.build, serve_args)
    if args.build:
        build()
    server = start_server(serve_args)
    try:
        # Byte check (Q1) first -- cheap and independent.
        brc = bytes_check(ORIGIN)
        if brc == 2:
            return 2
        candidates = 0 if args.full else args.candidates
        rcs = check_specs(specs, args.phase, candidates, brc,
                          args.update_golden, facts=facts)
        if brc != 0:
            print("  (bytes) FAIL: the served bundle differs from dist/tbc; "
                  "the mismatch list is printed above.")
        rc = overall_rc(list(rcs.values()))
        verdicts = ", ".join(
            f"{spec} {VERDICT_WORDS[r]}" for spec, r in rcs.items()
        )
        print(f"{CHECK_NAME}: {VERDICT_WORDS[rc]} ({verdicts}).")
        if lock_due(args, rc, facts, fork_head()):
            write_desktop_lock(specs, facts["forkCommit"])
        elif (rc != 0 and not args.update_golden
              and (args.phase, candidates) == (DESKTOP_PHASE, DEFAULT_CANDIDATES)):
            try:
                digest = goldens_digest(gated_specs(DESKTOP_PHASE), DESKTOP_PHASE,
                                        DEFAULT_CANDIDATES)
            except OSError:
                digest = "unreadable"
            print(last_pass_line(read_desktop_lock(), digest))
        return rc
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


def exit_on_signal(signum: int, _frame: object) -> None:
    # Python skips `finally` when a signal ends it, so main would leave the
    # wowsimtbc server on :3333 running (ticket 711). An exception runs it.
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), exit_on_signal)
    raise SystemExit(main())

# Pre-merge review — cut weak Upgrades tab tests

Request (owner, 2026-12-13, relayed by the session): a reviewer judged the
tab's tests (`.scratch/agent-reports/2026-12-13-general-task-upgrades-tab-test-volume.md`)
and the owner agreed to four cuts. On the exact pool-size pins: "that
sounds horrific and a bad test. i cant imagine what important thing its
testing and why it would have to be tested that way". On the store-fault
sweep: "yeah. whew." On test names that describe history or tooling:
"thats a testing for changing code not the test for acutal code, is what it
sounds like. yikes." On the hand-written dual-wield list, the owner asked
whether it is "better code (great) or duplicative or bad added code"; it is
duplicative. Then: "lets take care of those".

Reviewed ranges:

- Fork, `vendor/tbc-new-fork` on `fix/cut-weak-tab-tests`: `68841511f..827062ae8`,
  then the review fixes, amended into one commit (final `2d7bdd67a`).
- Main, on `fix/cut-weak-tab-tests`: the re-pin, the four desktop-gate pool
  cells moved to `data/desktop-gate/pool-cells.json` with
  `packages/core/test/desktop-gate-pool-cells.test.ts`, the scripts that read
  them, the parity test's browser stubs, and the provenance docs.

A fresh `general-task` reviewer (Opus) read both ranges and ran the checks:
`.scratch/agent-reports/2026-12-13-general-task-review-cut-weak-tab-tests.md`.
A second fresh reviewer applied `test-review.md`:
`.scratch/agent-reports/2026-12-13-general-task-test-review-cut-weak-tab-tests.md`.
A third fresh agent checked the store-fault fix against both breaks below.

Beyond the four cuts, two things were needed to keep existing checks working:

- The deleted fork fixture `model/pool_source.cells.fixture.json` had a second
  reader, the desktop gate's ticket-884 check. Its four gated cells moved to
  `data/desktop-gate/pool-cells.json`, checked against the fork's pool by the
  new core test. The reviewer said this keeps four pool-size pins the owner did
  not approve by name, and recommended keeping them, because the desktop gate
  already pins the same counts by hand and dropping them brings back ticket
  884's stale-pin bug.
- `pool.ts` now reads `canDualWield` through `PlayerSpecs.fromProto`, whose
  import reaches the i18n setup. The E-W3 parity test now installs the harness's
  browser stubs (`installForkBrowserGlobals`, moved out of
  `loadForkEngineEnvironment` unchanged) in place of its own `window` stub.

## Build check

All in the pair, `node --version` printing `v22.23.2` each time.

| Command                                                                                      | rc  | Result                                                                                         |
| -------------------------------------------------------------------------------------------- | --- | ---------------------------------------------------------------------------------------------- |
| fork `npm run test:locales`, `fmt`, `lint:js`, `type-check`                                  | 0   | each rc=0                                                                                      |
| fork `npx vitest run ui/features/upgrades ui/app/tabs/UpgradesTabBody ui/app/SimTabsSection` | 0   | `Test Files  110 passed (110)`, `Tests  1133 passed (1133)` (1301 at 68841511f)                |
| main `pnpm exec vitest run packages/core/test/wowsims-fork-parity.test.ts` (E-W3)            | 0   | `Tests  1 passed (1)`                                                                          |
| main `pnpm exec vitest run packages/core/test/desktop-gate-pool-cells.test.ts`               | 0   | 4 passed                                                                                       |
| `python3 scripts/check_desktop_tab_verdict.py`                                               | 0   | `check_desktop_tab_verdict.py ok (76 verdict cases, 4 gated specs)`                            |
| `python3 scripts/check_engine_port_drift.py`                                                 | 0   | `engine port drift check ok: 47 ported files match engine.md; ...`                             |
| `GOFLAGS=-buildvcs=false pnpm desktop-gate:check`                                            | 0   | `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS, enh PASS).` at `2d7bdd67a`               |
| `pnpm layout-gate:check`                                                                     | 0   | `layout gate: PASSED.` at `32a74ab8e`; at `2d7bdd67a` `SKIPPED -- tab layout source unchanged` |

## Disposition

| ID  | Axis      | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                 |
| --- | --------- | ----------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| F1  | Standards | fixed       | `saved_settings.test.ts:53` still named history ("saved before the source filter was"); renamed "restores an entry with no source filter, with every source shown"                                                                                                                                                                                                                            |
| T1  | Tests     | fixed       | The first five store-fault cases missed two store callers: a `.catch(() => undefined)` on `set-bonus-off.ts:38` and a catch on `set-phase.ts:137` both passed them. The test now faults the first read and the first write from each engine function that reaches the store (13 cases). Fresh check: break A fails call 51, break B fails calls 19 and 20; the old five-case file passes both |
| N2  | Notes     | fixed       | The removed pins were the fork's only guard for the Kael'thas filter at `pool_source.ts:88`. New rule test "leaves Kael'thas's temporary legendaries out of every ranked spec's pool" fails with the filter removed (`1 failed / 127 passed`) and passes with it                                                                                                                              |
| N5  | Notes     | fixed       | `settings_pool.test.ts:95`'s new name left out that sources with no zone come last; the name now says so                                                                                                                                                                                                                                                                                      |
| N3  | Notes     | wontfix     | `engine/pool.ts` imports `../spec_id`, the only engine file importing outside `engine/`. No cycle, and the engine runs on the main thread, so the spec registry and i18n are already loaded there                                                                                                                                                                                             |
| N4  | Notes     | wontfix     | The new pool-cells test does not check the fork is on the pinned commit, as the old `fixture_problems` did; other verify steps already check the pin                                                                                                                                                                                                                                          |
| N6  | Notes     | wontfix     | `pool-cells.json` repeats counts `check_desktop_tab.py`'s GATED derives from; the old fork fixture was a separate copy too, and the new test keeps both in step with the fork                                                                                                                                                                                                                 |
| N7  | Notes     | wontfix     | The uncommitted `data/wowsims-fork-desktop.lock.json` change the reviewer saw was this session's own desktop-gate run; it is committed with the re-pin                                                                                                                                                                                                                                        |
| N8  | Notes     | wontfix     | ADR-0038:286, closed tickets and old reviews still name the deleted fixture and `DUAL_WIELD_SPECS`; records stay as written                                                                                                                                                                                                                                                                   |
| T2  | Tests     | wontfix     | `desktop-gate-pool-cells.test.ts` repeats the heroic-five-man-only filter rather than calling the tab's default-source path; `pool_source.test.ts`'s 55-case loop already pins that the two agree                                                                                                                                                                                             |

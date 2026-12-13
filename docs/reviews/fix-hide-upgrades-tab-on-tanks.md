# Pre-merge review — hide the Upgrades tab on pages whose spec it does not rank

Request (owner, 2026-12-13, relayed by the session): "shoudlnt specs that
dont have it not even show the tab?", then "yes fix this. this \"ranking
data\" thing is idiotic, pure hallucination", and "dont bother changing
the PR text". The tab ranks 11 DPS specs; it also showed on the three tank
pages (bear druid, protection paladin, protection warrior), where Simulate
said "This spec has no ranking data yet." and the count said "No ranking
data for this spec".

Reviewed ranges:

- Fork, `vendor/tbc-new-fork` on `fix/hide-upgrades-tab-on-tanks`:
  `b55198066..b4becbc29` (the reviewed commit), then fix commit
  `2e358ec9a`, squashed to `dde6ee222` (tree equal to `2e358ec9a`).
- Main, on `fix/hide-upgrades-tab-on-tanks`: `e88abf20..cab0590b` (re-pin,
  regenerated `data/sim-implemented-effects.json`, the `rank-types.ts` row
  in `docs/fork-provenance/engine.md`), then the fixes below and the re-pin
  to `dde6ee222`.

A fresh `general-task` reviewer (Opus) read both ranges and ran the
checks. Its full report:
`.scratch/agent-reports/2026-12-13-general-task-review-hide-upgrades-tab.md`
in the pair. It also applied the pre-merge-review skill's test review.

## Build check

All in the pair, `node --version` printing `v22.23.2` each time.

| Command                                                                    | rc  | Result                                                                                                                                                                                      |
| -------------------------------------------------------------------------- | --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| fork `npm run test:locales`                                                | 0   | four locale files valid                                                                                                                                                                     |
| fork `npm run fmt`                                                         | 0   | all matched files formatted                                                                                                                                                                 |
| fork `npm run lint:js`                                                     | 0   | no warnings                                                                                                                                                                                 |
| fork `npm run type-check`                                                  | 0   | clean                                                                                                                                                                                       |
| fork `npx vitest run ui/features/upgrades ui/app` at `b4becbc29`           | 0   | `Test Files  128 passed (128)`, `Tests  1377 passed (1377)`                                                                                                                                 |
| the same at `2e358ec9a` (after fixes)                                      | 0   | `Test Files  128 passed (128)`, `Tests  1384 passed (1384)`                                                                                                                                 |
| main `pnpm exec vitest run packages/core/test/wowsims-fork-parity.test.ts` | 0   | `Tests  1 passed (1)`                                                                                                                                                                       |
| main `python3 scripts/check_engine_port_drift.py` (reviewer)               | 0   | `47 ported files match engine.md`                                                                                                                                                           |
| `GOFLAGS=-buildvcs=false pnpm desktop-gate:check` at `dde6ee222`           | 0   | `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS, enh PASS).`                                                                                                                           |
| `pnpm layout-gate:check` at `dde6ee222`                                    | 0   | `layout gate: PASSED. Advanced the baseline to 4804b8b59605...`, 11 fixtures, `failed 0`, `a11yFailed 0`                                                                                    |
| `GOFLAGS=-buildvcs=false pnpm verify`                                      | 1   | two failures: `fork-spec-pages.test.ts` (`specIdFor is not a function`, see V1) and the verify-cache case "moves with a GO variable", which fails only because the run itself set `GOFLAGS` |
| `pnpm verify` after V1                                                     | 0   | `gates: 332 ran, 0 skipped`; fork `Tests  3252 passed (3252)`; `layout: would run`, since V1 changed `test-tab-harness.mjs`                                                                 |
| `pnpm layout-gate:check` after V1                                          | 0   | `layout gate: PASSED. Advanced the baseline to 602e099635e7...`, `failed 0`, `a11yFailed 0`                                                                                                 |

## Spec

- Which pages show the tab: wowsims has 18 spec pages. The four healer
  pages are gear planners and hide every sim-only tab already. The other
  14 are the 11 DPS specs and the 3 tanks; `model/spec_id.ts:5-17` lists
  exactly the 11 DPS specs (reviewer, from `ui/sim/player/specs/*.ts` and
  `individual_sim_ui.tsx:114`).
- Upstream files: only `ui/app/SimTabsSection.tsx` changes, and no
  upstream line in it: one new import line, and a condition around the
  Upgrades tab's own `SimTabDef`, which the PR already adds.
- Removed: the `'not-implemented'` `RankErrorKind`, its `describeRunError`
  branch, the run session's no-toast case for it, the `unsupported_spec`
  and `eligible_count_unknown` strings and their schema entries, and the
  tests of those paths. Only tank pages reached them. A search of `ui/`,
  `assets/` and `schemas/` for "ranking data", `unsupported_spec`,
  `eligible_count_unknown` and `not-implemented` finds nothing.
- Kept: the `specIdFor` guards in `useUpgradesSettings.ts`,
  `follow_phase.ts`, `fixture.ts` and `run.ts`, because `specIdFor` returns
  `undefined` for other specs and the types need the narrowing. None shows
  text. `run.ts` refuses such a spec with kind `'internal'`.
- Lazy loading: the page imports `model/spec_id.ts` eagerly (the
  `lazy_load.test.ts` allow-list now has four files). `spec_id.ts` imports
  only the proto enum and one type. The reach test now starts from the tab
  list, `SimTabsSection.tsx`.

## Does merging need the owner

No. The owner asked for this fix and for it to be merged; the diff does
nothing beyond hiding the tab and removing the strings and paths only the
hidden pages reached (reviewer).

## Disposition

| ID  | Axis      | Disposition | Ticket / note                                                                                                                                                                                                                                                                              |
| --- | --------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R1  | Tests     | fixed       | `SimTabsSection.test.tsx` checked 2 of the 11 DPS pages. Now all 11. Fix check below: with hunter dropped from `spec_id.ts`, the old test passes (5 passed) and the new one fails on the hunter page                                                                                       |
| R2  | Standards | wontfix     | `SimTabsSection.tsx` comment "The four tabs that only mean something once a sim has run" counts three on tank pages. It is upstream's line, already edited with the owner's OK of that exact wording on 2026-12-11; rewording it would edit an upstream line again                         |
| R3  | Standards | fixed       | The `engine.md` row said nothing threw `'not-implemented'`; it now says the tab is hidden on those pages and `run.ts` refuses such a spec with `'internal'`                                                                                                                                |
| T1  | Tests     | fixed       | Test review delete: `UpgradesTabBody.unopened.test.tsx` row for an unranked spec, which can no longer mount the tab body. Removed; `closedPage` loses its spec parameter, which every caller set to ret                                                                                    |
| T2  | Tests     | fixed       | Test review delete: `format.test.ts` test of `describeRunError()`, which only read back a locale string. Removed                                                                                                                                                                           |
| V1  | Build     | fixed       | Found by `pnpm verify`: `packages/core/test/fork-spec-pages.test.ts` imported `specIdFor` from `run.ts`, which no longer exports it. It now imports `spec_id.ts` (`Tests  2 passed (2)`); the pointers in `scripts/tab-harness/README.md` and `test-tab-harness.mjs` name `spec_id.ts` too |
| N1  | Notes     | fixed       | Ticket 80 cited `not-implemented` in the fork. Comment added: the fork's list is clean; the ticket stays open for `packages/core/src/rank.ts:206`                                                                                                                                          |

## Fix check

Run by the session in the pair, `node --version` printing `v22.23.2`. R1,
with `[Spec.SpecHunter]: 'hunter'` deleted from `spec_id.ts` by hand:

- new test: `× has the Upgrades tab after Batch on the hunter page`,
  `Tests  1 failed | 13 passed (14)`;
- old test (stashed back): `Tests  5 passed (5)`;
- new test with `spec_id.ts` restored: `Tests  14 passed (14)`.

After all fixes: fmt, lint and type-check rc=0, and
`npx vitest run ui/features/upgrades ui/app` printed `Tests  1384 passed
(1384)` (1377 + 9 new DPS rows − 2 removed tests).

## Notes

- `run_session.ts:20` passes the error to `describeError`, whose one
  implementation now ignores it. Left as is; nobody asked for it.
- The reviewer could not prove from one commit that the tab test was
  written first. The session ran it red before the change: 3 failed (the
  three tank pages), 2 passed.

# Pre-merge review — name the check that shows the Upgrades tab

Request (owner, 2026-12-13, relayed by the session): on the condition
`{specIdFor(host.player.getSpec()) && (...)}` that dde6ee222 put in
`ui/app/SimTabsSection.tsx`, "maybe somewhere else there should be a
\"shouldShowUpgradesTab\" or something like that? its not clear what htis
code does or why it works the way it does other than it being part of a
conditional render." A reviewer proposed `shouldShowUpgradesTab(player)`
in `model/spec_id.ts`, after upstream's `shouldShowCritImmunity(player)`
in `stat_display.ts`, and the table renamed `SPEC_ID_BY_RANKED_SPEC`; the
owner said "yes".

Reviewed ranges:

- Fork, `vendor/tbc-new-fork` on `fix/should-show-upgrades-tab`:
  `dde6ee222..68841511f` (2 files, +7 −4).
- Main, on `fix/should-show-upgrades-tab`: the re-pin to `68841511f`,
  regenerated `data/sim-implemented-effects.json`, the renamed constant in
  the `scripts/tab-harness/test-tab-harness.mjs` comment, and the gate locks.

A fresh `general-task` reviewer (Opus) read both ranges and ran the checks.
Its full report:
`.scratch/agent-reports/2026-12-13-general-task-review-should-show-upgrades-tab.md`
in the main checkout. It found no problems and said merging does not need
the owner: the owner approved this exact change.

## Build check

All in the pair, `node --version` printing `v22.23.2` each time.

| Command                                                                                     | rc  | Result                                                                                      |
| ------------------------------------------------------------------------------------------- | --- | ------------------------------------------------------------------------------------------- |
| fork `npm run test:locales`, `fmt`, `lint:js`, `type-check`                                 | 0   | each rc=0                                                                                   |
| fork `npx vitest run ui/features/upgrades ui/app`                                           | 0   | `Test Files  128 passed (128)`, `Tests  1384 passed (1384)`                                 |
| fork `npx vitest run ui/features/upgrades/lazy_load.test.ts ui/app/SimTabsSection.test.tsx` | 0   | `Test Files  2 passed (2)`, `Tests  24 passed (24)`                                         |
| main `pnpm exec vitest run packages/core/test/fork-spec-pages.test.ts` (reviewer)           | 0   | `1 passed (2 tests)`                                                                        |
| `GOFLAGS=-buildvcs=false pnpm desktop-gate:check` at `68841511f`                            | 0   | `desktop-gate: PASS (ret PASS, mage PASS, rogue PASS, enh PASS).`                           |
| `pnpm layout-gate:check` at `68841511f`                                                     | 0   | `layout gate: PASSED. Advanced the baseline to fa874c97cfd9...`, `failed 0`, `a11yFailed 0` |

## Disposition

| ID  | Axis  | Disposition | Ticket / note                                                                                                                                                                                                                                |
| --- | ----- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | Notes | wontfix     | `docs/plans/all-wowsims-specs/foundation.md`, `options.md` and `healer-support-blocked.md` still name `SPEC_ID_BY_PROTO_SPEC`. They are dated plans already out of date (they cite `run.ts` and `upgrades_tab.tsx`); records stay as written |

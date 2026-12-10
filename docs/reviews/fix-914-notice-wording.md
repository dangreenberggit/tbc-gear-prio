# Review: fix/914-notice-wording (tab notice no longer says "out of date")

The branch answers ticket 914
(`.scratch/carry-forward/issues/914-tab-notice-says-out-of-date.md`). The
owner, 2026-12-10, in chat: ""out of date" is poor wording. the issue isn't
the date, it's that the simmed results don't match new settings", then
"q4: yes thats good" to the exact sentence
`These results were simmed with different settings.`, with the hint sentence
unchanged and the internal names kept.

## Range

- Fork half (`vendor/tbc-new-fork`, branch `fix/914-notice-wording`):
  `a4b923d24..7fa8e7f60`, one commit, "Say the results were simmed with
  different settings". It changes one line,
  `assets/locales/en/upgrades.json:48`.
- Main half: `1ee4288b..2bf4fb31`, one commit, "Re-pin fork for ticket 914
  notice wording": `data/wowsims-fork.lock.json` and
  `data/sim-implemented-effects.json`. A second commit adds this file and the
  layout baseline that `pnpm layout-gate:check` advanced in the pair.

## Reviewer

One fresh reviewer that did not build the change. The builder's report
(`.scratch/stage-gate/914-notice-wording/build.md`, gitignored, main
checkout) was read as claims and each claim below was re-run. Full report:
`.scratch/stage-gate/914-notice-wording/review-and-merge.md`.

## Checks

Each node command printed v22.23.2.

- The sentence is exactly the approved text: fork
  `git diff a4b923d24..7fa8e7f60` is one line,
  `"stale": "These results were simmed with different settings.",`.
  `stale_hint` still reads `Run again to rank with the current settings.`
  `StatusLine.tsx:62` renders `<strong>{stale}</strong> {stale_hint}`, so the
  full stop ends the bold sentence before the hint.
- Internal names are unchanged: the fork diff touches no other line, and
  `StaleNotice`, `useRunStale`, `upgrades-stale` and the `stale` key are
  where they were.
- True in every state the notice can show. `useRunStale.ts:14` shows it only
  when `selectSettledSignature` (`upgrades_store.ts:144-145`) is defined,
  which is only for status `done` or `stopped`, and the current
  `inputsSignature` (`run_inputs.ts:26-35`: page raid, encounter, phase, EP
  weights, plus the tab's iterations, candidate cap, sources, sets and prune)
  differs from the one the run recorded at start. In both statuses at least
  the current-gear DPS was simmed (`StatusLine.tsx` `done` and `stopped`
  cases), so "these results" always names something simmed, and with
  inputs other than the current ones. It goes away when the inputs match
  again, which the sentence does not contradict.
- No old wording left: `git grep -i 'out of date\|settings changed since'`
  in the fork, rc=1. In the main half, outside `.scratch` and the lock's
  history comment, `git grep -i 'settings changed since\|results may be out
of date'`, rc=1.
- Only the allowed wowsims file differs: in the pair's fork,
  `git diff --numstat --diff-filter=M upstream/master HEAD` prints only
  `6	0	ui/app/SimTabsSection.tsx`.
- Re-pin (`docs/agents/paired-worktrees.md` § Re-pin after a fork change):
  the lock's `commit` is `7fa8e7f601da757a9178f8eebc6266a7af26f364`, the
  pair fork's HEAD. The keys are unchanged; the new `_comment` starts with the
  whole old `_comment` and appends one dated ticket 914 sentence. `pushed` is
  `false`, which is right before the push; it is set back to `true` on `dev`
  after `git ls-remote` shows the pushed SHA. `data/sim-implemented-effects.json`
  changes only `forkCommit`, to the same SHA (226 implemented, as before).
- `unset GOFLAGS; TBC_VERIFY_FRESH=1 pnpm verify` in the pair: rc=0,
  `gates: 332 ran, 0 skipped`, `fork lint check ok at fork commit
7fa8e7f601da`.
- Fork `npx vitest run ui/features/upgrades ui/app/tabs/UpgradesTabBody`:
  `Test Files 110 passed (110)`, `Tests 1272 passed (1272)`, rc=0. Fork
  `npm run test:locales`: all four en files valid, rc=0.
- `pnpm layout-gate:check` in the pair: `layout gate: PASSED. Advanced the
baseline`, committed here.
- Screenshots, viewed: before
  `.scratch/stage-gate/914-notice-wording/stale-before.png`, after
  `.scratch/pr-demo/stale.png`. The bold sentence is the new text, the hint
  follows it, and the rest of the screen matches apart from "Took 5.0s." in
  place of "Took 5.3s." (run time varies).

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                          |
| --- | ----------- | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | Adversarial | wontfix     | A dev-only fixture load (`useFixtureWindowHooks.ts`, behind `FIXTURES_ENABLED`) records the page's signature at load time, so after a settings change the notice says the fixture was "simmed" with those settings though it was recorded elsewhere. Players never reach this path, and the old text had the same gap. |

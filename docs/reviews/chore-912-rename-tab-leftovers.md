# Review: chore/912-rename-tab-leftovers (tab names left from removed features)

The branch answers ticket 912
(`.scratch/carry-forward/issues/912-tab-names-left-from-removed-features.md`).
The owner asked for it on 2026-12-09, in chat, answering whether to fix the
naming leftovers before the wowsims PR: "q1: of course". The point is that a
wowsims maintainer reading the tab code meets no names for features the tab
no longer has. The review brief is
`.scratch/stage-gate/912-rename-tab-leftovers/review-brief.md` (gitignored,
main checkout).

## Range

- Fork half (`vendor/tbc-new-fork`, branch `chore/912-rename-tab-leftovers`):
  `8ab163713..a4b923d24`, one commit, "Rename tab names left from removed
  features". The reviewers read `8ab163713...213acc3db`. The review fixes
  went into `88f2274b2`, and the title fix (X1) into `a4b923d24`.
  `git diff 88f2274b2 a4b923d24` is that one test title. Pushed to `origin`
  (dangreenberggit/tbc-new): `git ls-remote origin
chore/912-rename-tab-leftovers` prints
  `a4b923d24272ceac34fe4fb53d039df639baca62`.
- Main half: `b2206270..HEAD`, one commit. It holds the lock re-pin,
  `data/sim-implemented-effects.json`, the layout baseline, the
  `docs/fork-provenance/engine.md` rows and 912 section, the
  set-bonus derivations doc bullet, the tab-recordings README paragraph,
  `packages/core/test/fork-set-net.test.ts`, and this file.

What changed:

1. `packageItemIds` is `addedPieceIds`. The ticket suggested `addedPieces`,
   but in the fork `addedPieces` already names the `PlacedItem[]` list
   (`set-bonus-values.ts:80`: `addedPieceIds: addedPieces.map(p => p.itemId)`),
   and this field holds `number[]` ids. All three reviewers agree.
2. `UnmeasuredReason` loses `'screened-out'`, together with the popover's
   check for it and the one test that set it. Nothing has written it since
   fork `3f2948ce1` (2026-11-01).
3. `setPotentialTerms` is `setPotentialBreakdown`.
4. The `'resolving'` progress stage is `'starting'`. This covers the locale
   key `upgrades_tab.progress.starting`, the en locale file and
   `schemas/upgrades.schema.json`. The shown text "Starting…" is unchanged.

The six frozen tab recordings and `fork-meta-repair.test.ts` keep the old
stored names (N1). The main repo's own engine and `apps/web` keep
`resolving`, because the main engine still reads logs (out of scope by the
ticket's last paragraph).

No existing wowsims file changes except the allowed one:
`git diff --numstat --diff-filter=M upstream/master HEAD` in the fork prints
only `6 0 ui/app/SimTabsSection.tsx`.

## Reviewers

Three fresh, read-only reviewers, then a fresh check of the fixes. Full
reports (gitignored, main checkout,
`.scratch/stage-gate/912-rename-tab-leftovers/`):

- Adversarial: `review-adversarial.md`. No findings.
- Standards + Spec: `review-standards-spec.md`. Nits S1 and S2.
- Domain + Tests: `review-domain-tests.md`. Nits D1 and T1, and the gap
  T2, which is older than the branch.
- Builder's fixes: `.scratch/agent-reports/2026-12-10-general-task-912-renames.md`
  § Review fixes.
- Check of the fixes: `fix-check-and-merge.md`. It found X1.

## Checks

By the reviewers, at fork `213acc3db` (each printed node v22.23.2):

- `TBC_VERIFY_FRESH=1 pnpm verify` in the pair: `gates: 332 ran, 0 skipped`,
  rc=0 (adversarial).
- Fork `tsc`, oxlint, `oxfmt --check` and `test-locales.mjs`: rc=0. Targeted
  fork tests: 4 files, 118 passed (standards-spec). The 5 changed fork test
  files: 130 passed. `fork-set-net.test.ts` passed 12/12 and
  `fork-meta-repair.test.ts` 1/1 (domain-tests).
- The domain-tests reviewer forced nine one-line breaks (M1-M10) in a
  scratch copy. Every kept test fails on at least one. The deleted test still
  passed with the marker check removed, so it never isolated the marker.
- All six recordings: every set marked `screened-out` (119 entries) also has
  `setScreen` mode `on` and `kept: false`, so the popover shows the same
  line after the removal.

By the check of the fixes, at fork `88f2274b2`, in a scratch copy:

- T2's test "names no screened line for a set the screen kept" fails with
  `set_bonus_popover.ts:159` changed to `if (!screen) return null;`:
  `AssertionError: expected { subLine: 'hover_hint', …(2) } to be null`,
  `Tests 1 failed | 30 passed (31)`, rc=1. On the real code:
  `Tests 31 passed (31)`, rc=0.
- S1 and D1: `npx tsc --noEmit -p .` rc=0, and the popover tests pass.
- `git diff 213acc3db 88f2274b2 -- '*.test.ts'` changes no test input or
  assertion: only titles, local names, T2's helper default `kept = false`
  and the new test.
- `git grep -i package -- ui/features/upgrades` in the fork: no output,
  rc=1.
- Every renamed title still matches its test, except one (X1).

After the title fix, at fork `a4b923d24`, in the pair (node v22.23.2):

- `npx vitest run ui/features/upgrades/model/rank_set_bonus_gear.test.ts`:
  15 passed, rc=0. `oxfmt --check` and `oxlint --max-warnings 0` on it:
  rc=0.
- `pnpm sim-implemented-effects:generate`: "226 implemented, 450 stub-only
  (fork commit a4b923d24272…)", rc=0.
- `pnpm layout-gate:check`: skipped, tab layout source unchanged since the
  last green run (digest 6c4019ff0f2b…), rc=0.
- `env -u GOFLAGS TBC_VERIFY_FRESH=1 pnpm verify`: fork suite 376 files,
  3223 tests passed; `gates: 332 ran, 0 skipped`, total 258.5s, rc=0.
- Upstream audit: `6 0 ui/app/SimTabsSection.tsx`, rc=0.

## Findings

- **S1** (standards, nit): `set_bonus_popover.ts:160` read `screen?.reason`,
  but after the removal `screen` is always defined there.
- **S2** (standards, nit): the edited bullet in
  `docs/set-bonus-fixture-derivations.md` broke the doc's line wrap (93
  characters, against 68-73 around it).
- **D1** (domain, nit): `RankingContext.ranking` still picked
  `'setBonuses'`, whose only reader the branch removed.
- **T1** (tests, nit): `packages/core/test/fixtures/tab-recordings/README.md`
  lists the stored keys the fork no longer writes and says no test reads
  them. It did not name the 912 keys, one of which
  `fork-meta-repair.test.ts` reads.
- **T2** (tests, older than the branch): no test checked that a set the
  screen kept gets no "screened" line.
- **P1** (all three reviewers, a note): fork test titles and local names
  still said "package", the word for the removed package sims.
- **X1** (fix check): the title "a count with no bonus runs its two check
  sims on its added pieces and nothing else" dropped the old clause "and is
  never a package". At fork `58ea52d98`, that clause named the closing loop
  of `rank_set_bonus_gear.test.ts`, which still asserts that every
  Thunderheart row's set-bonus terms are `[2, 4]`.
- **N1** (all three, a note): the frozen recordings keep `packageItemIds` and
  `"screened-out"`.
- **N2** (domain-tests, a note): `SetScreenOnSet.addedPieceIds` is written
  but never read in the fork.
- **N3** (domain-tests, a note): a ranking saved by an edited build, with the
  marker but no `setScreen`, would lose its "screened" line.
- **N4** (adversarial, a note): the lock's `branch` is
  `feat/upgrades-tab-react`, but the fork commit is not on
  `origin/feat/upgrades-tab-react` yet.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                                                                                                                                                    |
| --- | ----------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| S1  | Standards   | fixed       | `set_bonus_popover.ts:160` reads `screen.reason`. The `?? 'outside-band'` fallback stays, because `ScreenReason` also has kept reasons. Fork `tsc` rc=0, popover tests 31 passed (`fix-check-and-merge.md` check 2).                                                                                                                                                                                                             |
| S2  | Standards   | fixed       | The bullet is rewrapped; its longest line is 71 characters.                                                                                                                                                                                                                                                                                                                                                                      |
| D1  | Domain      | fixed       | The `Pick` is `'cutoff' or 'brokenSetValues' or 'setScreen'`. A type change only: `useResultsView.ts:59` passes the whole ranking. Fork `tsc` rc=0.                                                                                                                                                                                                                                                                              |
| T1  | Tests       | fixed       | The README has a paragraph naming `setBonuses[].packageItemIds`, `setScreen.sets[].packageItemIds` and `unmeasured: "screened-out"`, and says `fork-meta-repair.test.ts` reads the setScreen key.                                                                                                                                                                                                                                |
| T2  | Tests       | fixed       | New test "names no screened line for a set the screen kept". It fails on the `if (!screen) return null;` break (rc=1) and passes on the real code (31 passed, rc=0), `fix-check-and-merge.md` check 1.                                                                                                                                                                                                                           |
| P1  | Spec        | fixed       | Ten fork test files renamed, with no input or assertion change (`git diff 213acc3db 88f2274b2`). `git grep -i package -- ui/features/upgrades` prints nothing.                                                                                                                                                                                                                                                                   |
| X1  | Fix check   | fixed       | Fork `a4b923d24` renames the test "a count with no bonus runs its two check sims on its added pieces and nothing else, and no row counts it as a set-bonus term". `git diff 88f2274b2 a4b923d24` is that one line; the file passes 15 of 15.                                                                                                                                                                                     |
| N1  | Adversarial | wontfix     | The recordings are frozen output from fork `b908771dd`. `fork-meta-repair.test.ts:122` and `:392` read the stored `packageItemIds` as data. If someone re-records them, the key goes missing and the test fails loudly at the `O1_PACKAGE_REPAIRS` compare (`:344`), not silently (domain-tests reviewer, by renaming the key in a copy). The stored `"screened-out"` values are read by no test. T1 records this in the README. |
| N2  | Domain      | wontfix     | Older than the branch, and outside a rename ticket. It is recorded output for analysis (`review-domain-tests.md` M9).                                                                                                                                                                                                                                                                                                            |
| N3  | Domain      | wontfix     | No such file exists. The tab stores no rankings (`model/run.ts:51`, `MemoryStore`), and only the dev fixture loader can load one. Every old writer and all 119 stored markers come with `kept: false`, which the popover still reads.                                                                                                                                                                                            |
| N4  | Adversarial | wontfix     | The normal state for a pair before merge. Landing fast-forwards the main folder's `feat/upgrades-tab-react` to `a4b923d24` and pushes it to `origin`.                                                                                                                                                                                                                                                                            |

## Merge needs the owner?

- Adversarial: no. The data-shape, schema and locale-key changes are the
  renames the ticket names.
- Standards + Spec: no, for the same reason. Item 4 stayed a plain rename.
- Domain + Tests: "yes, narrowly". The branch changes data shapes and a
  schema, and it picked `addedPieceIds` over the ticket's `addedPieces`.
  The reviewer recommends accepting that name, and says that if the
  owner's ticket approval covers the shape changes, the branch is a clean
  merge.
- Coordinator's decision: merging does not need the owner. The renames,
  the schema and locale-key changes, and the removal of a dead value are
  exactly what ticket 912 asks for, and the owner asked for that ticket
  ("q1: of course", 2026-12-09). Players see no change. `addedPieceIds`
  replaces `addedPieces` because `addedPieces` already names placed items,
  and all three reviewers agree.

## Notes

- Fixes added without being asked: oxfmt rewraps in two spots, and the
  derivations bullet now says a dropped set gets no `setBonuses` entry and
  is listed in `setIdsNotValued` (`set-bonus-values.ts:37-39`). Neither
  changes behaviour.
- No browser run. The "Starting…" string is unchanged.

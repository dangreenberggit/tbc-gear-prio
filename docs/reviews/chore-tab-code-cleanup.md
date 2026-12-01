# Pre-merge review — chore/tab-code-cleanup

Diffed against: `dev...chore/tab-code-cleanup` (main base `ffba2f63`), and
the fork range `863f6b208..f47726030` in the pair's `vendor/tbc-new-fork`.
The reviewers saw the fork up to `ec7cdf733`; `f47726030` holds the fixes.

The request: the owner will open a PR from the fork to `wowsims/tbc-new`.
The owner, 2026-12-01: "ticket numbers and "the fork" have no place in the
code whatosever." On eight EP-weight files: "have an agent check if those
should exist. i dont know why we would be adding something like that."

Reviewers: three fresh agents, one per axis (adversarial, domain,
standards + spec), with no memory of writing the branch. Their full reports
are in the pair's `.scratch/agent-reports/2026-12-01-review-*.md`.

## Adversarial

- **A1.** The new check missed other ways of writing the same text:
  `ticket: 899`, `Ticket-899`, `(#899)`, `this fork`, `our fork`,
  `the forks`, "the fork" with two spaces, and a fork commit such as
  `(fork 6379f9c44)`. Shown by running the check's matcher on those strings.
  The same finding names two places that still carry project text: the
  equip exporter's `repo: 'dangreenberggit/tbc-new'` (see P2) and
  `"source": "tbc-new-fork ..."` in 11 EP-weight copies (see P3).
- **A2.** The comment on the parity test's inline runner
  (`packages/core/test/wowsims-fork-parity.test.ts:915`) said a drifted key
  would miss. Recordings are stored and looked up by the same fork
  `simCacheKey` (lines 459-476, 929, 942), so it cannot miss for that reason.
  The test is no weaker than with the deleted runner; only the comment was
  false.
- **A3.** `run_progress.test.ts:48` said the Bulk tab rounds elapsed time
  with `toFixed(1)`. It does not: `ElapsedTime.tsx` calls
  `formatDurationSeconds`, which rounds to whole seconds
  (`ui/sim/utils/format.ts:15,41-44`). Same finding as D1 and P4.

`pnpm verify` rc=0, "gates: 1551 ran, 0 skipped".

## Domain

- **D1.** Same as A3, with the history: `toFixed(1)` came from wowsims' old
  UI, which upstream commit `7b539641d` deleted. `formatElapsed` had no
  caller outside its test.
- **D2.** `docs/fork-provenance/data.md` said the eight EP files were copied
  "with every file" the phase map named; the map also named ret's P3
  (main `2c8e3654`), which fork `35c055922` did not copy.

Every other wowsims fact the diff states held against the fork's own code,
including the new worker-pool comment (`ui/sim/sim.ts:122`,
`ui/sim/wasm/bulk_sim/batch.ts:54-61,129`, `sim/core/sim_concurrent.go:43-51`,
`sim/core/sim.go:249-252`).

## Standards + Spec

### Spec

- **P1.** Plan labels `(A3)`, `(A4)` and `(D2)` ended three test titles in
  `hooks/useUpgradesStore.test.ts:68,78,93`.
- **P2.** `tools/export_equip_eligibility.mts:90` wrote
  `repo: 'dangreenberggit/tbc-new'` into its output. No script reads
  `generatedFrom`.
- **P3.** Eleven bundled EP-weight copies name `tbc-new-fork` in their
  `"source"` field, and their `"pin"` is a commit only the fork has
  (`282d7b77…`, `b603564e…`; `git branch -r --contains` lists no wowsims
  branch). Three notes call wowsims "Upstream". The copies must byte-match
  their sources under `data/presets/`, so the fix is a re-pin of those
  sources to a wowsims commit, not a rewording. See Open for the owner.
- **P4.** Same as A3.
- **P5.** The brief's premise for item 3 was false: the parity test did
  import `recorded_sim_runner.ts`. The branch replaced it with an inline
  runner that keys and fails the same way. Not a defect.

### Standards

- **S1.** Main commit `e50eab7a` wires `fork-project-text:check` into verify,
  but the script arrives in `b84d9b55`; `pnpm verify` at `e50eab7a` alone
  would fail on the missing file.
- **S2.** The check did not use `scripts/_fork_gate.py`, so it read whatever
  commit the clone had checked out. It also reads tracked files only.
- **S3.** The self-test left two temp repos behind on each run.
- **S4.** The docstring did not say what the pattern misses.

## Fixes

Fork `f47726030` deletes `formatElapsed` and its test (A3, D1, P4), drops the
three plan labels (P1), and stops the exporter writing the repo name (P2).
Main `a8893dd7` re-pins to it, regenerates `data/equip-eligibility.json`
(only `_comment` and `generatedFrom` change; `specs` and `itemCount` are
the same), rewords the parity comment (A2) and the data.md sentence (D2),
and changes `scripts/check_fork_project_text.py` (A1, S2, S3, S4).

A fresh agent checked the fixes
(`.scratch/agent-reports/2026-12-01-review-fix-check.md` in the pair). It
grafted the new self-tests onto the old script and they failed, 3 of 8:
"missed 'ticket: 899'", "missed 'the fork'", and the pin test "rc 0". Each
of the eight new strings missed on its own against the old pattern. At
HEAD: "self-test ok (8 tests)", and the real check printed "fork
project-text check ok: 301 tab files name no ticket and not the fork". No
temp folders were left. `formatElapsed`, the plan labels and
`dangreenberggit` are gone from the tab's files, and the fork diff touches
only `ui/features/upgrades`.

## Check output

`node --version; pnpm verify` in the pair after the fixes: `v22.23.2`, rc=0.

```
fork lint check ok at fork commit f47726030257: oxlint clean over ui/features/upgrades, ui/app/tabs/UpgradesTabBody.tsx (--deny-warnings), fork type-check clean, oxfmt clean over the 302 files changed since 24606be6bae2
fork tests check ok at fork commit f47726030257: vitest run, whole suite (Test Files  378 passed (378); Tests  3150 passed (3150)); test-locales.mjs passed
fork project-text check ok: 301 tab files name no ticket and not the fork
fork data copies check ok: 14 bundled copies byte-match their data/ sources; no unlisted JSON
gates: 1551 ran, 0 skipped
layout: skipped -- the fork's built dist/ is absent
```

## Open for the owner

P3 is not fixed and has no row below, because a deferral needs the owner's
agreement. Removing `tbc-new-fork` and the fork-only pins from the EP-weight
copies means re-pinning 11 sources under `data/presets/` to a wowsims
commit and syncing the copies. That is a data change, not a rewording.
Recommendation: a ticket for that re-pin, then add `tbc-new-fork` to the
check's pattern.

## Notes

- The branch also rewords "upstream" to the name of the wowsims part meant
  (the Bulk tab, the gear picker, the sim) and renames `upstream*` imports
  to `sim*`. The owner named ticket numbers and "the fork", not "upstream";
  the rewording keeps each comment true for a wowsims reader.
- The fork branch is on origin at `f47726030` (`git ls-remote`), so the lock
  now says `pushed: true`.

## Disposition

Tickets are the source of truth for deferred work; this table links them.
Machine-readable for `pnpm land` / `merge-ready`. Disposition is exactly
`fixed` | `defer` | `wontfix`.

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                            |
| --- | ----------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A1  | Adversarial | fixed       | New self-test cases in `scripts/check_fork_project_text.py`; failed on the old pattern, pass at `a8893dd7`                                                               |
| A2  | Adversarial | fixed       | Parity comment reworded in `a8893dd7`; store and lookup keys checked at test lines 461-481, 930, 943                                                                     |
| A3  | Adversarial | fixed       | `formatElapsed` and its test deleted in fork `f47726030`                                                                                                                 |
| D1  | Domain      | fixed       | Same fix as A3                                                                                                                                                           |
| D2  | Domain      | fixed       | data.md sentence reworded in `a8893dd7`; checked against fork `35c055922` and main `2c8e3654`                                                                            |
| P1  | Spec        | fixed       | Labels dropped in fork `f47726030`                                                                                                                                       |
| P2  | Spec        | fixed       | `repo` dropped in fork `f47726030`; `data/equip-eligibility.json` regenerated; `pnpm equip-eligibility:check` ok                                                         |
| P4  | Spec        | fixed       | Same fix as A3                                                                                                                                                           |
| P5  | Spec        | wontfix     | Not a defect: the inline runner keys and fails as the deleted one did                                                                                                    |
| S1  | Standards   | wontfix     | History only: the branch merges as one unit and verify passes at its head                                                                                                |
| S2  | Standards   | fixed       | The check now calls `require_pinned_fork`; self-test `test_main_refuses_a_fork_not_at_the_pin`. Tracked-only stays: a fork file must be committed before a re-pin anyway |
| S3  | Standards   | fixed       | Self-test removes its temp folders; fix check counted none left                                                                                                          |
| S4  | Standards   | fixed       | Docstring names what the pattern misses                                                                                                                                  |

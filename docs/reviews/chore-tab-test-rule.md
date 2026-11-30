# Pre-merge review — chore/tab-test-rule

Reviewed range: main `3a1254a7..1b6dfe6d`, fork `test/tab-test-rule`
`817640964..c53736a0f`. Fixes for this review: fork `c53736a0f..863f6b208`
(`c50e00478` for A2, A3 and P1; `863f6b208` for A1) and the main re-pins
that name them, checked below under `## Fix check`. The
last main commit re-pins to `863f6b208` and records the A1 fix here.

The branch does two things the owner approved. It adds the tab test rule
paragraph to `docs/workflow.md` § Testing: seams and where tests go, word
for word from "Final text (ready to paste)" in
`.scratch/agent-reports/2026-11-30-general-task-tab-test-rule.md` (main
checkout, gitignored; owner: "sure the text is fine"). And it rewrites the
five checks in the fork's `ui/features/upgrades/model/run.test.ts` that
asserted on what was handed to the mocked `rankUpgrades`, with no coverage
lost, touching only tab test files.

Dispatch: an adversarial reviewer and a Standards + Spec reviewer
(`code-review` skill), each `general-task` on Opus with fresh context, run
in parallel. The domain axis does not apply: the diff changes tests and one
doc paragraph; the one game-data claim (which gem fills a socket) was
checked by both reviewers against `assets/database/db.json` and the bundled
weights files. Full reports (gitignored, in the pair
`/home/daniel/Code/lulz/tbc-wt/tab-test-rule`):
`.scratch/agent-reports/2026-11-30-general-task-tab-test-rule-adversarial.md`
and `...-standards-spec.md`.

## How each of the five checks was handled

The implementer proved each one with a temporary break of `model/run.ts`
(one in `model/data/data.ts`), run against the old `run.test.ts` from
`817640964` and the new tests, then reverted:

| Old check                                     | Now                                                                                                                                                                                                        | Break the old check caught                                                             | New test that fails on it                                                                                                                      |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| 1. per-build weights handed to the engine     | `run.test.ts` checks the preset the run returns; `data.test.ts` checks each preset maps to its own file; `run_engine.test.ts` shows sockets fill by the reported set (Arms, Fury, Survival, Beast Mastery) | weights file by spec, not preset; preset ignores talents; SV mapped to BM in `data.ts` | the Arms socket row; the five `run.test.ts` rows; `data.test.ts` hunter-sv; the Survival socket row for a Survival-to-BM swap in `run.ts` (A1) |
| 2. preset and weights paired                  | the `run_engine.test.ts` socket test                                                                                                                                                                       | engine weights only from the spec                                                      | the Arms socket row                                                                                                                            |
| 3. the context's runner and store handed over | deleted (fix A2/P1); `run_engine.test.ts` first test and `run_session.test.ts` "builds the run context once…" cover it                                                                                     | a fresh store per run; another runner                                                  | `run_engine.test.ts` first test (and 21 more for the runner)                                                                                   |
| 4. excluded sources handed over               | `run_engine.test.ts` "with a raid excluded, ranks none of the pool items that drop only there"                                                                                                             | excluded sources dropped                                                               | that test                                                                                                                                      |
| 5. refusal before any engine call             | `run.test.ts` refusal test also checks no progress and no rows                                                                                                                                             | guard moved after the engine with a `?? 'ret'` weights fallback                        | that test                                                                                                                                      |

## Adversarial

- **A1.** `model/run.ts:104`: `epWeightsFileFor(epWeightsPreset ===
'hunter-sv' ? 'hunter' : epWeightsPreset)` fails the old tests and passes
  the new suite (1183 passed). The Survival and Beast Mastery weights files
  hold equal numbers at this pin, so the swap changes nothing the run
  returns, sends or shows; only the old assertion on the mocked call's
  arguments, which the new rule bans, could see it.
- **A2.** `run.test.ts:186-195` "uses the one context the tab keeps across
  two runs": after the rewrite its only assertion is
  `expect(build).toHaveBeenCalledTimes(1)` on the test's own
  `kept ??= build()` cache, true for any run that calls `getRunContext`. A
  fresh store per run passed it.
- **A3.** `run_engine.test.ts:217-224`: under Fury weights Bold Living Ruby
  (24027) ties at 8 EP with Don Rodrigo's Heart (30571) and Don Amancio's
  Heart (30598); the Ruby wins because `bestGemForSocket` keeps the first of
  equals (`engine/candidate-gems.ts:307`) and it comes first in the list.
  The comment did not say so, nor that the legs' one socket is blue.

## Standards + Spec

All five checks are accounted for, `RunProgressDialog.test.tsx` is
untouched, no changed fork file exists on `upstream/master`, and the
paragraph is verbatim with every name it cites present.

- **P1.** Same as A2: the kept context test checks nothing about the code,
  which none of the brief's three allowed outcomes covers, and it counts
  calls where the count is not the behaviour it names.
- **S1.** `data/wowsims-fork.lock.json` `_comment`: the new sentence called
  one test two ("weights pairing" and "socket filling"), left out that the
  per-build test stayed in `run.test.ts`, and did not mention the runner and
  store check. `paired-worktrees.md` § Re-pin: the comment "is the log of
  what each fork commit changed and why".
- **S2.** `run.test.ts:86-97`: the five-build rows run real talent strings
  through `rankForPlayer`, which repeats `epWeightsPresetFor`'s rule already
  tested in `data/data.test.ts`.

Added beyond the brief, both in its intent: the `epWeightsFileFor` identity
test in `data.test.ts` (the only place SV and BM can be told apart), and
made-up raid sources on the `run_engine.test.ts` pool for the exclusion
test.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                                                                                                                                                                                                            |
| --- | ----------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Adversarial | fixed       | fork `863f6b208`: `run_engine.test.ts` mocks the Survival weights file with crit at 1.05 (the bundled one has Beast Mastery's numbers), and the socket test's new "for Survival talents" row fails on the A1 break (`expected Set{ '[24028]' } to deeply equal Set{ '[24048]' }`); see `## Fix check`    |
| A2  | Adversarial | fixed       | fork `c50e00478` deletes the test; a fresh store per run fails `run_engine.test.ts` "sims at its iterations on the runner and store it was given…", and a context built per call fails `run_session.test.ts` "builds the run context once, on first use, and reuses it across runs" (see `## Fix check`) |
| A3  | Adversarial | fixed       | fork `c50e00478`: the socket test's comment names the three-way tie, the first-of-equals rule and the blue socket                                                                                                                                                                                        |
| P1  | Spec        | fixed       | same as A2                                                                                                                                                                                                                                                                                               |
| S1  | Standards   | fixed       | the re-pin to `c50e00478` replaces the sentence with one that lists each of the five outcomes                                                                                                                                                                                                            |
| S2  | Standards   | wontfix     | the rows predate the branch and the brief kept them; the run layer adds that it reads the page's talents and returns the preset, which rows differing only by talents (SV/BM, Arms/Fury) show                                                                                                            |

## Fix check

A fresh agent (`modest-task` on Opus; the GLM worker failed with
`401 API key expired`) copied the fork at `c50e00478` to a throwaway folder
(`diff -rq` of `ui/` printed nothing):

- Three files before any change: `Tests 43 passed (43)`.
- M1, `store: new MemoryStore()` in the `rankUpgrades` call: one test
  failed of 43, `run_engine.test.ts` `run_engine.test.ts` "sims at its
  iterations on the runner and store it was given…".
- M2, `getRunContext: () => createRunContext(env.runner)` in
  `run_session.ts:92`: rc=1, `Tests 2 failed | 41 passed (43)`, including
  `run_session.test.ts` "builds the run context once, on first use, and
  reuses it across runs".
- Full tab suite after restoring: `Test Files 108 passed (108)`,
  `Tests 1182 passed (1182)`, rc=0. Source fork status clean, head
  `c50e00478`.
- A1, at `863f6b208` (the implementer; the coordinator asked for this fix
  after the first pass): with `run.ts:104` changed to
  `epWeightsFileFor(epWeightsPreset === 'hunter-sv' ? 'hunter' : epWeightsPreset)`,
  the three run test files printed `Tests 1 failed | 34 passed (35)`, rc=1,
  failing only "fills candidates’ sockets by the EP weights of the set it
  reports, for Survival talents" with
  `expected Set{ '[24028]' } to deeply equal Set{ '[24048]' }`. Reverted:
  `Tests 35 passed (35)`, rc=0. Full tab suite: `Test Files 108 passed
(108)`, `Tests 1184 passed (1184)`, rc=0.
- The fixer, after each re-pin: `pnpm verify` printed `gates: 1549 ran, 0
skipped`, layout skipped (source unchanged), rc=0; fork `tsc --noEmit`
  rc=0, `oxlint --max-warnings 0` rc=0, `oxfmt --check` clean.

## Notes

- `itemEp: itemEpFor(weights)` at `run.ts:121` is unchecked before and
  after this branch, and excluding two raids at once is unchecked through
  the run (the pure filter tests may cover it; hypothesis, untested). Both
  gaps predate the branch.
- `run_engine.test.ts`'s first test counts `store.puts` on a subclass of
  the tab's own `MemoryStore`, close to what the new paragraph bans; this
  branch did not change it.
- The `docs/workflow.md` paragraph is an agent-read doc, but the owner
  approved its exact text and the brief said not to reword it, so it had no
  `writing-for-agents` pass here.

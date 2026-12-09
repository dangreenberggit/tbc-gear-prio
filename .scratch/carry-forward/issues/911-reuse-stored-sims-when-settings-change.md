Status: open
Type: investigation
Origin: owner, 2026-12-09, in chat (answer to Q8 of the `feat/pr-loc-cuts` merge, relayed verbatim by the orchestrating session)
Blocks: none
Blocked by: the wowsims Upgrades tab PR being opened
Related: 526

# Could stored sims make a run after a small settings change faster?

This is an investigation ticket, to look into right after the wowsims PR. Nothing
is to be built until the findings are back and the owner decides.

## The owner's words

2026-12-09, verbatim, after deciding to keep the `cache` cut:

> the only way i could see this specific kind of cache being really useful and paying off is if it also served changed sim settings: for example if someone expanded the source list for items, but other settings remained the same, and therefore a cache of what was already just simmed could be super helpful. If this sounds like a useful thing we could throw investigating that into a future task before the PR

## What is known

- The `cache` cut (`feat/pr-loc-cuts`, 2026-12-08) removed only the
  whole-ranking cache: the stored finished ranking and the hash of the run's
  inputs that keyed it. The per-sim store remains
  (`vendor/tbc-new-fork/ui/features/upgrades/model/engine/sim-calls.ts`,
  `readCachedSim` and `cacheSimResult`, keyed by the request, the sim version
  and the run options).
- That store lives in memory for one page session. Neither cache ever
  survived a reload: a reload starts a full run on both builds
  (`.scratch/agent-reports/2026-12-09-general-task-pr-loc-merge-prep.md`
  in the main checkout, item A2).
- In the 2026-12-09 window, a second press of Run with nothing changed was
  served entirely from the per-sim store: all 944 sims of the feral uncapped
  run, no sims sent, the same 718 rows. It took 16.1 s, against about 274 s
  for the first run (`docs/reviews/feat-pr-loc-cuts.md`, "Gates and live
  checks, 2026-12-09").

## What to find out

1. In the real tab, whether widening the source list with nothing else
   changed sims only the new items, with every other row read from the store.
   Untested.
2. Which setting changes throw stored sims away, because they change the
   request, the sim version or the run options that key the store.
3. Where the 16 s of a full replay from the store goes.

## What would close this

A written finding, linked here, that answers the three questions with a
command or steps a reader can re-run, and a short note of what a change
would take if the answer to 1 is no. The owner then decides whether to build
anything.

## Comments

**2026-12-09, owner, in chat (verbatim):** "save 911 for right after the PR, actually." So the investigation waits until the wowsims Upgrades tab PR is opened.

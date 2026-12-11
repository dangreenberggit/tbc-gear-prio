Status: open
Type: task
Origin: owner, 2026-12-09, in chat ("q2: sounds good", answering when the 1 ms sleep goes into the tab: later, once wowsims has it)
Blocks: none
Blocked by: wowsims taking the 1 ms sleep fix (branch `fix/wasm-stop-sleep` on dangreenberggit/tbc-new; the owner opens the PR)
Related: 563

# Stop in the tab waits up to one sim until wowsims takes the sleep fix

In the browser, Stop waits for each running sim to finish: about 7 s for
ret and 15 s for feral. The cause is one wowsims line. `sim/core/sim.go:341`
sleeps 1 µs after each progress report, which never lets the browser read
the abort. A 1 ms sleep does. On wowsims' own ret page it cut the median
Stop wait from 8.9 s to 0.16 s, with no slowdown that showed. Evidence:
`.scratch/stage-gate/563-stop-cancels-sims/wowsims-evidence/wowsims-stop-evidence.md`
and `abort-explanation.md`.

The tab's own Stop work (563) needs no change to benefit.

## Done means

- After wowsims merges the fix, the engine pin moves past it
  (`docs/agents/upstream-catch-up.md`).
- A live Stop on :5173 with `WASM_WORKER=1` closes in under 1 s, measured
  with `.scratch/stage-gate/563-stop-cancels-sims/stop-timing.mjs`.
- If wowsims rejects or changes the fix, bring that back to the owner.
  The tab does not carry its own edit to `sim.go`.

## Owner, 2026-12-10

Asked "When will you open the sleep-fix PR?", the owner answered:
"apparently never unless we do a good job with this". Nothing has been
posted on wowsims.

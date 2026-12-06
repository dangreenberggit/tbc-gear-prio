Status: open
Type: task
Origin: owner, chat session on the wowsims PR, 2026-12-06; filed on branch `chore/tab-test-load`
Blocks: none
Blocked by: none

# Measure the meta-gem repair time when worn gear has empty sockets

Low priority. It does not block the wowsims PR.

The Upgrades tab's meta-gem repair search made the Malorne set-bonus tests
slow when the worn gear had empty sockets: `rank_set_unmeasured_breaks`
took 17.1 s for its 5 tests (slowest 8.8 s), and 0.6 s once the worn pieces
were gemmed (`.scratch/agent-reports/2026-12-06-general-task-slow-tab-tests.md:66-76`
for the times, `:85-91` for the cause; gitignored, in the main checkout).
No time per ranking was measured. The code is ours, in the fork repo
dangreenberggit/tbc-new, and none of it is in wowsims:

- `ui/features/upgrades/model/engine/meta-repair.ts`: `repairMetaGems`,
  `bestMinimalRepair`
- gem scoring: `ui/features/upgrades/model/engine/stats.ts` `epScore`

The owner on 2026-12-06: "its a very niche scenario of a player caring
enough to use this tool but wearing gear with no gems, so we wont let this
hold us up".

## Task

Measure the repair on a realistic player setup: worn gear with empty
sockets, and a candidate that turns off the meta gem. Speed it up only if a
player would notice the time it adds to a run.

## Done when

The report gives the measured time per ranking on that setup and the
command that measured it, and either a fix with before and after times or
the reason none is needed.

# Engineering workflow

How work gets done in this repo. `AGENTS.md` carries the summary every
agent session should read; this is the detail behind it.

Everything here is designed to be **harness-agnostic** — it runs the same
whether the driver is Claude Code, Cursor, Codex, or a human at a terminal.
The gates are scripts and git hooks, not prompts. Agent-facing docs only
ever say "run `pnpm verify`" — none of them describe _how_ to satisfy it,
because that would need updating every time a tool changes.

## Branch model

- **`main`** — gated state. Receives a merge only when a `PLAN.md` § 14 gate
  (phase or Stage 3T) is fully checked off in
  [`docs/verification-log.md`](verification-log.md), tagged `phase-1`,
  `phase-2`, etc., or `tab-1` for Stage 3T. Direct commits are refused by
  `.githooks/pre-commit`. The gate rule itself is a convention that a reader
  checks, not a hook: no hook reads PLAN.md or the verification log
  (`grep -c 'PLAN.md\|verification-log' .githooks/pre-commit` → 0).
- **`dev`** — integration branch. Takes direct commits for small workflow/doc
  changes; feature work branches off it.
- **`feat/<slug>`** (or `phase-N/<slug>` for PLAN.md phase work) — one
  feature, branched off `dev`, merged back with `--no-ff` so it stays one
  revertable unit in history.

## The loop

1. **Branch off `dev` in a workspace of its own:** `feat/<slug>`, or
   `phase-N/<slug>` for a PLAN.md phase. The main folder stays on `dev`.
   Every session working on `dev` shares that folder, so switching it moves
   their work onto your branch. Get a workspace from a helper started with
   its own worktree, or, for fork work, with `pnpm wt:pair`. Merge from the
   main folder with `pnpm merge-to-dev <branch>`. The git hooks refuse a
   commit in the main folder on any other branch made from `dev` since
   2026-11-29 (older branches lack the hook).
2. Red → green, one slice at a time (see the `tdd` skill). Commits:
   `~/.claude/AGENTS.md` § Git.
3. `pnpm verify` before every push. This runs typecheck, lint, format check,
   and tests in one command — it's the thing every gate below actually
   calls, so there's one definition of "passing," not a different one per
   tool. It leaves out the old CLI pipeline's checks and tests, which
   `pnpm verify:pipeline` runs on demand. Run it when a change touches
   `apps/web`, `packages/core/src`, `data/`, or a test that `PIPELINE_TESTS`
   in `vitest.config.ts` names.
4. Run the `pre-merge-review` skill **before** any merge to `dev`. Three independent
   axes review the diff, each with fresh context (no memory of writing the
   code):
   - **Adversarial** — correctness bugs, silent-failure modes, test theatre
     ([`.agents/reviews/adversarial.md`](../.agents/reviews/adversarial.md))
   - **Domain** — TBC/WCL/wowsims facts checked against
     [`stage0-findings.md`](stage0-findings.md) and
     [`verification-log.md`](verification-log.md)
     ([`.agents/reviews/domain.md`](../.agents/reviews/domain.md))
   - **Standards + Spec** — the existing `code-review` skill, unchanged

   Findings go in `docs/reviews/<branch>.md` (commit that file on the
   feature branch). **`pnpm merge-to-dev` does not run this review** — it only
   checks that the file and Disposition table exist. **Tickets are the
   source of truth for deferred work** — every `defer` creates
   `.scratch/carry-forward/issues/<NN>-<slug>.md` and the Disposition table
   only links it. See [`docs/agents/issue-tracker.md`](agents/issue-tracker.md).
   List anytime: `pnpm issues:open`.

   **Agent tooling** is the exception to this review. The list is
   `TOOLING_PATHS` in `scripts/check_merge_ready.py`, and the owner
   approves every change to it. A tooling-only branch gets the
   `instruction-review` skill in its place. On a mixed branch the product
   review covers the files that
   `python scripts/check_merge_ready.py --product-files` prints. On a
   tooling-only branch, `pnpm merge-to-dev` needs no review file; a
   review file that exists is still checked.

   Launch mini-loops for the new tickets a review files unless there is a
   stated reason to defer them: delegate to a planner, then the plan to an
   executor, then an independent reviewer.

5. **Ask the user, then `pnpm merge-to-dev`.** The merge ask follows
   `~/.claude/AGENTS.md` § Git; here the branch's review is
   the review file, or for a tooling-only branch the `instruction-review`
   result. `pnpm merge-to-dev` is the only supported door. It merges
   into `dev` only after three checks pass: `pnpm verify`; the review and
   ticket check, run by the branch's copy of `scripts/check_merge_ready.py`
   and again by the local `dev` branch's copy; and the Upgrades-tab layout check, which can skip
   without blocking (cases: `run()` in `scripts/check_layout_gate.py`).
   Do not merge into `dev` by hand. On `phase-N/*`, open `Blocks: phase-N`
   tickets require `--ack-open-blockers` (or close / re-block them first).
   `pnpm merge-to-dev --check-only` runs the same checks and merges
   nothing. `pnpm merge-ready` is quicker: it runs only the review and
   ticket check, by both copies. For a branch in a pair, and for what
   `--check-only` does there, see
   `docs/agents/paired-worktrees.md` § Land it on dev.

6. `main` receives a merge from `dev` only when a `PLAN.md` § 14 gate (a
   phase or Stage 3T) is fully checked off in `docs/verification-log.md`;
   tag it (`phase-N`, or `tab-1` for Stage 3T).

### Parallel fan-out (optional)

When a feature or phase branch has independent slices, use the
`parallel-phase` skill instead of serializing everything in one checkout.
Workers get their own worktree or clone, or a pair (`pnpm wt:pair`) when
the slice reads or edits the fork; they merge **into the feature
branch** (the delegator prefers to merge — it already planned the fit; a
dedicated merger is the fallback). After fan-in, `pnpm verify` on that tip,
then `pre-merge-review`, then wait for the user's ask before `pnpm merge-to-dev` into `dev`. The
skill is harness-agnostic: plain git plus optional Claude Code / Codex /
Cursor adapters. See the global `parallel-phase` skill
(`~/.claude/skills/parallel-phase/SKILL.md`) and this repo's values in
`docs/agents/parallel-phase-project.md`.

## Gates — what's enforced vs. advisory

| Gate                                                                                                         | Enforcement                                                                                                                                                                                                                                                                                                                                                                                                                                                | Escape hatch                                                  |
| ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| `pnpm verify` before push                                                                                    | `.githooks/pre-push` refuses the push on failure                                                                                                                                                                                                                                                                                                                                                                                                           | `git push --no-verify`                                        |
| No direct commits to `main`                                                                                  | `.githooks/pre-commit` refuses the commit                                                                                                                                                                                                                                                                                                                                                                                                                  | `git commit --no-verify`                                      |
| Main folder stays on `dev`                                                                                   | `.githooks/pre-commit` and `pre-merge-commit` refuse a commit or merge commit in the main checkout on any other branch that carries these hooks (`scripts/check_main_folder_guard.py`)                                                                                                                                                                                                                                                                     | `git commit --no-verify`; `git merge --no-verify`             |
| `pnpm verify` pass cache                                                                                     | `scripts/run_verify.mjs` runs no step, or only `format:check` and `desktop-gate:unit:check` (`INERT_READERS`) when only paths that only they read changed, such as docs or the desktop goldens, if a green run left a stamp for those inputs; on a full run, `fork-tests:check` and `fork-lint:check` are skipped when a green run of that step left a stamp for the same fork files and the fork's HEAD is the lock's commit (`scripts/verify_cache.mjs`) | `TBC_VERIFY_FRESH=1 pnpm verify`                              |
| `pnpm verify` on every push/PR                                                                               | GitHub Actions (`.github/workflows/verify.yml`)                                                                                                                                                                                                                                                                                                                                                                                                            | none — this is the backstop                                   |
| Purity of `packages/core/src` (no fs/net/`process`/`console` outside `seams/`)                               | ESLint (`eslint.config.js`), runs inside `pnpm verify`                                                                                                                                                                                                                                                                                                                                                                                                     | none, short of disabling the rule inline                      |
| Merge to `dev`                                                                                               | `pnpm merge-to-dev` + pre-commit refuses merge commits on `dev` without `TBC_ALLOW_DEV_MERGE=1`                                                                                                                                                                                                                                                                                                                                                            | `TBC_ALLOW_DEV_MERGE=1 git merge …`; `git commit --no-verify` |
| Review file before merge to `dev`                                                                            | `pnpm merge-to-dev` / `merge-ready` fail with no `docs/reviews/<branch>.md`, except when every changed file is on `TOOLING_PATHS` (`scripts/check_merge_ready.py`)                                                                                                                                                                                                                                                                                         | none                                                          |
| Deferred findings filed as tickets                                                                           | `pnpm merge-to-dev` / `merge-ready` — every `defer` links an open carry-forward ticket                                                                                                                                                                                                                                                                                                                                                                     | `wontfix` with a reason, or fix on branch                     |
| Phase open-blockers seen                                                                                     | `pnpm merge-to-dev` on `phase-N/*` fails if `Blocks: phase-N` tickets are open                                                                                                                                                                                                                                                                                                                                                                             | `--ack-open-blockers`                                         |
| Comments (`~/.claude/AGENTS.md` § Development; `vendor/tbc-new-fork/ui/`: `AGENTS.md` § The forked tab repo) | Not mechanically enforced — a `pre-merge-review` finding                                                                                                                                                                                                                                                                                                                                                                                                   | —                                                             |

**The escape hatch is real and intentional** — spikes and throwaway
exploration shouldn't be blocked by the full gate. It's safe specifically
because it only skips the _local_ hook: a branch pushed with `--no-verify`
still hits CI, which has no bypass. Never use `--no-verify` / `merge-to-dev --no-verify`
/ `TBC_ALLOW_DEV_MERGE=1` on `dev` or `main` for real work. Never merge to
`dev` with a raw `git merge` when `pnpm merge-to-dev` exists — that bypasses the
ticket check (the pre-commit hook blocks it unless the escape env is set).

## Why lint-staged runs with `--no-stash --no-hide-partially-staged`

`.githooks/pre-commit` runs `npx lint-staged --no-stash
--no-hide-partially-staged`. Both flags exist to make one failure mode
impossible: **a lock race must never destroy working-tree content.**

By default lint-staged backs the tree up in a git stash, and its recovery
path (`lib/gitWorkflow.js`, `restoreOriginalState`) runs `git reset --hard
HEAD` and _then_ `git stash apply --index`. If another git process holds
`.git/index.lock` in between, the reset has already wiped the tree and the
apply fails. Parallel agents share this checkout, so that race is routine
here, not exotic. Ticket 235 records a real occurrence in which several
hundred lines of unstaged work were lost.

Measured on lint-staged 16.4.0 with a harness that holds `.git/index.lock`
across the recovery window (`.scratch/repro-235/repro.sh`, run as
`bash .scratch/repro-235/repro.sh <mode> "$PWD/node_modules/.bin/lint-staged" <lab-dir>`):

| Config                                  | Unstaged WIP after a lock race         |
| --------------------------------------- | -------------------------------------- |
| default (stash on)                      | removed from the tree, left in a stash |
| `--no-stash` alone                      | removed from the tree, **no stash**    |
| `--no-stash --no-hide-partially-staged` | **intact**                             |

`--no-stash` alone is not enough: hiding partially staged changes writes a
patch that also has to be re-applied, and the same lock blocks that — with
the backup stash now disabled, nothing holds the content. Only disabling
both movements leaves the tree genuinely untouched.

**The trade-off, measured** (`.scratch/repro-235/happy-path.sh`): with these
flags the unstaged half of a _partially staged_ file is formatted and
committed along with the staged half. That is an accepted cost here, because
this repo already commits with a deliberately dirty tree — `.lintstagedrc`
matches `*`, so everything dirty rides along regardless. Losing work is
unrecoverable; committing slightly more than intended is fixable with
`git reset` and a second commit.

The version is pinned to `~16.4.0`. lint-staged 15 is **not** an acceptable
fallback: there `--no-stash` implies `--no-hide-partially-staged` and cannot
be separated (upstream fixed the implication in 16.1.1), and lint-staged 17
requires Node `>=22.22.1`. Upstream has no `index.lock` retry — the race
itself is unfixed (lint-staged issue
[#842](https://github.com/lint-staged/lint-staged/issues/842)), which is why
the mitigation is to remove the destructive recovery path rather than wait
for a fix.

## Why no coverage threshold

A global percentage gate contradicts the `tdd` skill's own rule — "test
only at pre-agreed seams" — and in practice it reliably produces exactly
the tautological tests `tdd`'s `tests.md` warns against, written solely to
move the number. Coverage is collected and reported (`vitest.config.ts`)
so a regression is visible, but it doesn't fail the build. The actual
sturdiness argument is narrower and stronger: `PLAN.md` § 6 already commits to
testing the whole engine at its one real interface (`rankUpgrades`) using
recorded fixtures at all three seams, so the full pipeline runs
deterministically offline in a unit test. That's the thing worth protecting
— not a line-coverage percentage.

## Why a lint rule instead of a design pattern for purity

`PLAN.md` § 4 states the rule directly: "enforced by lint rule, not by good
intentions." `packages/core/src` has zero filesystem, network, `process`,
or `console` access outside `seams/`, `cli.ts` and `cli-wiring.ts` (the
exemption list in `eslint.config.js`) — everything crosses one
of the three seams (`GearSource`, `SimRunner`, `Store`). This is what makes
the fixture-replay test possible at all: if I/O could leak in anywhere,
"runs offline from fixtures" would need auditing on every change instead of
being true by construction.

## Never derive a type from a JSON import

**A JSON import always widens to `string`.** Under `resolveJsonModule`,
`import k from "./k.json"` types `k.kinds` as `string[]`, never a literal
union, and `as const` cannot rescue it (TS1355 — a JSON import is not a
literal). So this type-checks and asserts nothing:

```ts
type Kind = (typeof k.kinds)[number]; // = string
const bad: Kind = "not-a-kind"; // compiles clean
```

Any `extends` assertion written against such a type passes vacuously. **This
is worse than no check**, because it reads as rigour. The repo hit it twice —
concluding `SimSlotName` "would need codegen, impossible" (ticket 24), then
writing a union/JSON assertion where one direction was silently meaningless
(ticket 28 follow-up).

**The rule: JSON is a value source of truth, never a type source of truth.**
When a list must be shared with the Python scripts _and_ typed in TypeScript,
add it to `scripts/generate_json_literal_types.py`, which emits committed
`as const` code. Typed code imports the generated `.ts`, Python reads the
JSON, and `pnpm verify` fails if they drift.

If you find yourself writing a comment explaining why an assertion is safe
despite the widening, generate the type instead.

## Testing: seams and where tests go

Invoke the `tdd` skill for any red/green work. The word **seam** means two
different things across the docs; this section fixes both.

**Architectural seams are three and only three**: `GearSource`,
`SimRunner`, `Store` (`PLAN.md` § 5), each with a recorded adapter, so the
engine runs deterministically offline from committed fixtures. Do not
introduce a fourth port without agreeing it first. That is a rule about
adapters, not about test placement.

**Where tests go.** The primary test is at the module interface
(`rankUpgrades`) through the recorded adapters; that is what `tdd`'s
"test at the seam" means here. Pure functions are also unit-tested
directly, no agreement needed, where the logic is intricate and
independently valuable: the gem solver, the ranking statistics, the 19→17
slot mapping, `applyView` (`PLAN.md` § 6). They touch no port and need no
adapter. What is banned is asserting on stage internals: the eight stages
must stay reorganisable without touching a test.

**Where the Upgrades tab's tests go.** These are the tab's agreed seams in
`tdd`'s sense; paths are under `vendor/tbc-new-fork/ui/features/upgrades/`.
Test each rule once, at the lowest of these layers that can show it. A layer
above tests only what it adds.

1. **The engine** (`model/engine/`), as the paragraph above says for the main
   repo: `rankUpgrades` through the three ports with the fakes in `testing/`,
   and intricate pure functions directly.
2. **The pool and the view models:** the pure functions that build the
   candidate pool and turn a run and the settings into the rows, counts,
   figures and words the tab shows.
3. **The run function,** `rankForPlayer` in `model/run.ts`. Check the options
   it passes the engine through what the real engine ranks, with a fake runner
   from `getRunContext`. What it adds around the engine, such as progress,
   Stop and failure, may be tested over a mocked engine.
4. **The tab store and the run session,** through their actions and
   selectors.
5. **Hooks, components and the tab body,** with testing-library: what each
   shows from what it is given, and its clicks, focus, ARIA and responsive
   classes.

Mock what a unit test cannot have: the live sim page, its store and the
adapters that read the page; wowhead icons; layout; and the worker pool,
which above layer 3 means the run function or `createRunContext`. For items
and gems, `withTestDatabase` (`testing/database_mock.ts`) serves the test data
through wowsims' real `Database`. Mock one of the tab's own modules only to
script what the test needs from it, such as a failure. Check what the code
returns, shows, or sends across a mocked boundary, never what it handed one of
the tab's own modules. Expected values come from outside the code under test:
a literal, a worked example, or a measurement whose method the test states.
Count calls or renders only when the count is the behaviour the test names, or
guards a slowdown someone measured; give the measurement in a comment.

## CI

`.github/workflows/verify.yml` runs `pnpm install --frozen-lockfile`, then
`pnpm run sync:wowsims:restore` (fetches gitignored `vendor/wowsims/` from
`data/wowsims.lock.json` over HTTPS — still **no secrets and no native
binary**) and `pnpm run sync:atlasloot:restore`, then `pnpm run verify` on every push and on PRs into `dev`/`main`. It does
not run `pnpm verify:pipeline`.

## Pre-merge review, in more detail

Fresh context for each axis, the order of reviewers to try, and what
to do on a rate-limit wall: `~/.claude/skills/pre-merge-review/SKILL.md`
§ 1. Review, and `~/.claude/model-policy.md` § Four lanes and
§ Parallelism vs serial.

The domain axis exists because PLAN.md and its findings docs carry a lot of
hard-won, non-obvious facts (the 19→17 slot mapping, which enchant ID
namespace WCL actually uses, why race can't be read from a log) that are
easy to silently contradict weeks later without anyone noticing until the
numbers come out wrong.

## Adding a spec phase / closing a gate

1. Do the work on `phase-N/<slug>` branches off `dev`.
2. Check off `PLAN.md` § 14's gate items as they're actually verified — with
   evidence, in `docs/verification-log.md`, not just checked.
3. Once every item for that gate is checked, merge `dev` → `main` and tag
   it: `git tag phase-N` (`tab-1` for Stage 3T).
4. The next phase doesn't start until that tag exists.

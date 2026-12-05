Status: closed
Type: task
Origin: owner, chat session on branch `comment-policy-check`, 2026-12-04; audit `.scratch/agent-reports/2026-12-04-general-task-styling-md-deviations.md` (gitignored, in worktree `/home/daniel/.t3/worktrees/tbc-gear-prio/comment-policy-check-28df5b38ede40341`)
Blocks: none
Blocked by: none

# Keep an annotated tab copy; strip comments for the PR

The Upgrades tab code in `vendor/tbc-new-fork` (branch
`feat/upgrades-tab-react`, at `0919a27b3` when filed) has far more
comments than wowsims' own code. The PR to wowsims should follow its
`ui/STYLING.md`.

The PR-ready version is the fork branch `upgrades-tab-pr-clean`
(`8b8b1be9a` on 2026-12-03, 5 commits on upstream `24606be6b`). It has
the same code as `feat/upgrades-tab-react` minus 53 dev-only files,
and it still carries the comments (5,440 comment lines in the tab's
`.ts`/`.tsx`, against 5,522 on the working branch). `upgrades-tab-pr`
(`39544fd1f`) has the same content with the full history. The comment
rule agents follow is `AGENTS.md` § The forked tab repo.

## What the owner asked for

Owner, 2026-12-04, word for word:

- "i see no reason to ignore their styling . md. if you find one let me know i guess"
- "in tbc gear prio id like to save an annotated version, and have the PR-ready version be cleaned up. dont do this yet."

So the work has two parts:

1. Save the commented version of the tab code in this repo
   (tbc-gear-prio).
2. Make the fork's PR-ready version clean: comments removed, and the
   other STYLING.md gaps the audit lists fixed.

## How far to cut comments (settled)

Cut back to upstream's level. Keep only comments that explain
something other code depends on, such as the one at the top of
upstream's `persistence.ts`. Owner, 2026-12-05, agreeing to that
recommendation:

> "agreed. if a comment really seems necessary beyond that, its
> probably because the naming and organization of the functions are not
> clear enough (this is why we've tried to avoid ai-generated jargon
> throughout the project, which is often super ambiguous and the
> opposite of actual intelligent jargon and technical terms)"

So when a comment seems needed beyond that, fix the names or how the
functions are organized instead.

Why it was a question: `STYLING.md:116` bans comments in `.css`, "same
rule as `.ts`/`.tsx`". But wowsims'
`.github/skills/wowsims-ui/references/persistence.md:5` and `:56` ask for
comments in a `.ts` file, and upstream's own `.tsx` files have about 3
comment lines per file. Ours have about 8 per `.tsx` file and about 28
per `.ts` file. These counts come from a rough grep of lines that start
with `//`, `/*` or `*`, at `24606be6b` and `0919a27b3`.

Owner, same message: "we will simply rely less on global comment rules
when this project and intended upgrades tab feature have different
rules".

## Where the annotated version is kept (settled)

The owner, 2026-12-05, said "yes" to keeping it as a tag on the fork. The
tag is `upgrades-tab-annotated` on fork commit `0919a27b3` (the tip of
`feat/upgrades-tab-react` then), pushed to `origin`
(`dangreenberggit/tbc-new`). Read a file from it:

    git -C vendor/tbc-new-fork show upgrades-tab-annotated:<path>

## Progress (2026-12-05)

The work is on branch `chore/906-strip-tab-comments` in both repos (pair
`strip-tab-comments`). `feat/upgrades-tab-react` has not moved.

- Fork `e192d82f2` removes the comments, test labels included, and renames
  or splits code where a comment carried meaning. Four comments stay, each
  a rule other code depends on: three in the engine and the load-order
  comment in `tools/export_equip_eligibility.mts`.
- Fork `825fa4cbd` to `e54e45293` fix the STYLING.md gaps the audit lists
  (#2 to #6). Left, with reasons, in the report
  `.scratch/agent-reports/2026-12-05-general-task-906-strip-tab-comments.md`
  (gitignored, in the pair's main-repo worktree).
- `docs/fork-provenance/engine.md` § Comments removed records the engine
  renames.

## Evidence

The audit lists each STYLING.md rule the tab breaks, with its line
number and file:line examples, and the rules it keeps. It did not check
commit history (`STYLING.md:237-263`).

## Closed (2026-12-05)

The comment strip and the STYLING.md fixes merged to dev as `bc434a2b`,
pinned to fork `e54e45293`, which `origin/feat/upgrades-tab-react` now
contains. The pre-merge review is `docs/reviews/chore-906-strip-tab-comments.md`.

Verified by: tbc-gear-prio@bc434a2b, tbc-new-fork@e54e45293, docs/reviews/chore-906-strip-tab-comments.md

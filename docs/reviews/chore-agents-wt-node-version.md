# Review: chore/agents-wt-node-version

Instruction review (`instruction-review` skill, full path) of one sentence
in `AGENTS.md` § Spawning. The branch changes only agent tooling
(`TOOLING_PATHS` in `scripts/check_merge_ready.py`), so this review stands
in for the product review (`docs/workflow.md` § The loop, step 4).

## The change

Old:

> It runs `node --version` in the same shell command as each `node`, `pnpm`
> or test command, for example `node --version; pnpm verify`;

New:

> It runs `node --version` in the same shell command as each `node`, `pnpm`
> or test command, for example `node --version; pnpm verify`, except a
> `pnpm wt:*` command, which must be the whole call to leave the sandbox
> (`docs/agents/paired-worktrees.md`);

The owner approved this exact text in chat on 2026-11-30. Intent: a
workhorse sends `pnpm wt:commit`, `wt:pair`, `wt:unpair` and `wt:sync` as
the plain whole call, so they match `sandbox.excludedCommands` and run
outside the sandbox. Background: `docs/reviews/fix-wt-sync.md`.

## Check 1: cold reader

A fresh Sonnet workhorse (`simple-task`; `glm-flash-task` returned
`model_not_found` 404) got the new section and a dry job: `pnpm verify` in
the pair, then `wt:commit`, then `wt:sync`. It planned
`cd <pair> && { node --version; pnpm verify; ... }` for verify and the plain
whole call for both `wt:*` commands, quoting the new "except a `pnpm wt:*`
command" clause for each. That is the intent. No finding.

## Check 2: other files

| File                                                                      | Result                                                                                                    |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `docs/agents/paired-worktrees.md` § Work in it, § Remove it               | agrees: `wt:commit`, `wt:sync`, `wt:unpair` are sent as the whole call, no `cd`, `-C` or `; echo`         |
| `~/.claude_router/settings.json` `sandbox.excludedCommands`               | agrees for `wt:pair`, `wt:unpair`, `wt:commit`; `wt:sync` is not listed yet (N1)                          |
| `docs/agents/known-traps.md` § Before running node / pnpm / test commands | agrees: it asks for `node --version` before diagnosing test output; `wt:*` commands run no tests          |
| `~/.claude/routing.md`, `~/.claude/model-policy.md`, agent definitions    | agree: no other `node --version` rule (`grep -rn "node --version"` printed nothing beyond known-traps.md) |

## Check 3: trial run

Same live job for both texts, fresh Sonnet workhorse each: commit this
branch's `AGENTS.md` change in the pair with `pnpm wt:commit`.

- Old text: sent `node --version; pnpm wt:commit agents-wt-node -m "..." -- AGENTS.md; echo "rc=$?"`.
  Printed `v22.23.2`, then `fatal: Unable to create '.../.git/worktrees/agents-wt-node/index.lock': Read-only file system`, rc=128. No commit.
- New text: sent `pnpm wt:commit agents-wt-node -m "..." -- AGENTS.md` as the whole call.
  Printed `[chore/agents-wt-node-version 33c37404] Exempt pnpm wt commands from the node --version prefix`.

Pass: the new run shows the intended behaviour and the old run does not.

## Notes

- N1: `wt:sync` leaves the sandbox only once the owner adds
  `"pnpm wt:sync *"` to `sandbox.excludedCommands`. The new sentence names
  a requirement, not a guarantee, and `paired-worktrees.md` § Work in it
  already says this, so a plain `wt:sync` fails as it did before.
- N2: the cold reader asked whether `wt:commit` and `wt:sync` count under
  the unchanged sentence "may run a `node`, `pnpm` or test command that
  writes no tracked file". It still ran them, as the caller asked.

## Disposition

| ID  | Axis               | Disposition | Ticket / note                                                                                           |
| --- | ------------------ | ----------- | ------------------------------------------------------------------------------------------------------- |
| N1  | Instruction review | wontfix     | The setting is the owner's to add; `docs/agents/paired-worktrees.md` § Work in it already documents it. |
| N2  | Instruction review | wontfix     | Unchanged sentence outside the owner-approved edit; the reader still did the intended thing.            |

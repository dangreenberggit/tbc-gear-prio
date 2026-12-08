# Paired worktrees

A **pair** is a main-repo worktree that has its own fork worktree at
`vendor/tbc-new-fork`. `pnpm wt:pair` makes one and `pnpm wt:unpair` removes
it (`scripts/worktree_pair.py`). Every gate finds the fork as
`<checkout>/vendor/tbc-new-fork`, so in a pair each gate reads that pair's
fork and that pair's lock, with no change to the gates.

Edit the fork or check out a fork branch only in a pair, so the main
checkout's clone stays on the fork lock's `branch` for "Main folder: merge
the fork side" below.

A plain worktree, such as a T3 worktree, has no fork. It suits a branch
that changes only Markdown outside `docs/fork-provenance/` and files under
`.claude/`, `.agents/` or `.scratch/` (`needsFork` in
`scripts/verify_fork_guard.mjs`). For such a branch, `pnpm verify` prints
"changes no file that needs it" and lets the fork gates skip; `git push` and
`pnpm merge-to-dev <branch>` run the same verify, so neither needs anything
more. For a branch that changes any other file, verify refuses and lists
those files. A worker then stops and reports this to whoever sent it.
Otherwise move the work to a pair: commit it, run `git switch --detach` in
the plain worktree (a branch checked out in another folder cannot be used),
then make the pair with `<branch>` and `--fork-detached` as § Make one says.

Set up a plain worktree once with `pnpm install --frozen-lockfile`, then
`pnpm run sync:wowsims:restore` and `pnpm run sync:atlasloot:restore`, as CI
does. Until then `pnpm verify` refuses and names each restore still to run
(pnpm 12 installs `node_modules` by itself before it runs `pnpm verify`), and
a commit without `node_modules` is refused with the install command, because
the git hook runs without pnpm.

## Make one

```
pnpm wt:pair <name> <main-branch> <fork-branch>
pnpm wt:pair <name> <main-branch> --fork-detached
```

Add `-b` to create the main branch from `dev` and `--new-fork-branch` to
create the fork branch at the lock's commit; a branch checked out in
another folder cannot be used. Make a pair without asking the owner,
through a subagent like any `pnpm` call. Subagents start in the folder
they were spawned from, not the pair: give each one the pair's path, and
have it use `git -C <pair>`, `pnpm -C <pair>` and absolute paths under the
pair.

`<name>` is 1-23 characters of a-z, 0-9 and `-`, starting with a letter or
digit. Flags: `python scripts/worktree_pair.py pair --help`. The pair is made
at `<parent of the main checkout>/tbc-wt/<name>`, outside the repo. The
command applies Windows' 260-character path limit on every OS
(`length_problem` in `scripts/worktree_pair.py`), so a long parent path is
refused on Linux too. The
command copies `vendor/` inputs from the main checkout, installs, and runs
`make proto` and `make go-to-ts`.

It takes about 1.5 minutes, or about 3 with `--build`, so give the shell call
a 600000 ms timeout or run it in the background. It is done when it prints
`pair ready` with no `WARNING` line after it; a warning names a missing or
mismatched `vendor/` input and the command that restores it.

If the fork branch's HEAD is not the commit the pair's
`data/wowsims-fork.lock.json` pins, the fork gates exit 2 until the lock names
it. The command prints a note when that is the case. See
`docs/agents/known-traps.md` § Before moving the wowsims engine pin.

## Re-pin after a fork change

A fork change is always two steps: commit inside the fork
(`git -C <pair>/vendor/tbc-new-fork ...`), then in the pair's main-repo
worktree bump `data/wowsims-fork.lock.json`'s `commit` to the new fork SHA,
run `pnpm sim-implemented-effects:generate` (it refuses until the lock
names the fork's HEAD, so bump the lock first), and `pnpm verify`. Read the
lock file's `_comment` history before touching it: it is the log of what
each fork commit changed and why. The PROVENANCE cycle for ported engine
files: `docs/agents/known-traps.md` § Before editing a ported engine file and
§ Before moving the wowsims engine pin.

## Work in it

- **Memory.** Memory is kept per folder, so a session opened in the pair
  folder (needed only for the live tab) starts with no memory notes (ticket
  572). The owner's notes are in
  `~/.claude/projects/-home-daniel-Code-lulz-tbc-gear-prio/memory/` (copied
  there from Windows on 2026-10-18; that Claude Code reads this folder for the
  main checkout is untested).
- **Subagents.** A subagent starts in the spawning session's folder, not the
  pair. Give it the pair's path and have it use `git -C <pair>` and
  `pnpm -C <pair>`. `pnpm -C <pair> verify` checks the pair: in a scratch pair
  on 2026-10-10 it failed on that pair's missing `constants_auto_gen.ts`,
  which the main checkout's fork has.
- **Main commits.** Commit the pair's main half with
  `pnpm wt:commit <name> <git commit args>`, for example
  `pnpm wt:commit tab-sort -m "Sort the list"`. Send it as the whole Bash
  call in plain text: no `cd`, no `-C`, no `; echo`, as § Remove it says
  for unpair. The sandbox keeps `.git/worktrees` read-only, so
  `git -C <pair> commit` fails on its `index.lock`; only this exact form
  runs outside it. Allowed flags: `-m`/`--message`, `-a`/`--all`,
  `--amend`, `--no-edit`, `--allow-empty`, `-q`/`--quiet`, and paths after
  `--`; the refusal lists them. To commit a new file, put it after `--`:
  `wt:commit` runs `git add` on what the paths match, then commits, for
  example `pnpm wt:commit tab-sort -m "Add the review" -- docs/reviews/x.md`.
  `-a` skips new files, `git -C <pair> add` fails on the same
  `index.lock`, and `-a` with paths is refused.
- **Merge `dev` in.** Run `pnpm wt:sync <name>`, sent as plain text like
  `wt:commit`: `git -C <pair> merge dev` fails in the sandbox for the same
  reason. It runs `git merge --no-edit refs/heads/dev` in the pair's main
  half (a fast-forward when the branch has no commits of its own). It takes the pair name and nothing else. It refuses a name that
  is not a registered pair, a detached HEAD, and uncommitted or untracked
  files. On a conflict it prints git's `CONFLICT` lines and leaves the merge
  in progress; run while a merge is in progress, it refuses and names the
  next step. Fix the files, then run
  `pnpm wt:commit <name> -a --no-edit`: `-a` stages every tracked change, so
  the resolved files go in, and `--no-edit` keeps git's merge message.
  `wt:commit` refuses while `git diff --check` still finds a conflict marker.
  That check cannot see a binary file, and `-a` commits what is on disk,
  which for a conflicted binary file is the branch's side (`:2:`); to take
  `dev`'s (`:3:`), write `git -C <pair> show :3:<path> > <pair>/<path>`.
  The sandbox cannot run `git merge --abort` in a pair either, so if you
  cannot resolve a conflict, stop and report it to whoever sent you.
  `wt:sync` touches only the main half: the fork clone's `.git/worktrees` is writable
  in the sandbox, so `git -C <pair>/vendor/tbc-new-fork ...` runs as it is.
  It leaves the sandbox through the `"pnpm wt:sync *"` entry in
  `sandbox.excludedCommands` of `~/.claude_router/settings.json` (added
  2026-12-01).
- **Fork commits.** Commit with `git -C <pair>/vendor/tbc-new-fork`, then
  re-pin the pair's lock. § Re-pin after a fork change has the full cycle.
- **Live tab.** One session at a time runs it. In `.claude/launch.json` and
  `pnpm tab:dev`, vite
  must have port 5173 (`--strictPort`) and the backend port 3333
  (`autoPort: false`), and each serves the fork of the folder that started
  it. Use servers already on those ports only when your session started them
  (`preview_list` shows them). Otherwise find the folder from the process:
  both servers run with the fork as their working directory, so
  `ss -ltnp 'sport = :3333'` (or `:5173`) gives the pid and
  `readlink /proc/<pid>/cwd` names the fork, and with it the folder. If the
  servers belong to another folder, the live tab is taken until that session
  stops them.
  `wowsims-fork-prod` (port 4180) always serves the main checkout's `dist/`.
- **Live tab from a pair (agents).** A pair's fork has no `dist/` unless
  `wt:pair` ran with `--build`; without it the page hangs in `waitForInit`
  and loads no gear. Build it with
  `make -C <pair>/vendor/tbc-new-fork dist/tbc/.dirstamp`. Start the backend
  with `node <pair>/scripts/dev-tab.mjs backend`: it writes the gitignored
  `binary_dist/` stub that `sim/web/main.go` imports, builds the pair's
  `wowsimtbc` and serves on 3333, as the `wowsims-backend` entry in
  `.claude/launch.json` does. Start the pair's vite on a free port
  (`node <pair>/scripts/dev-tab.mjs frontend --frontend-port <port>`) and give
  scripts that drive it
  (`tab-fixtures:record`, `tab-fixtures:smoke`) `TBC_FORK_PORT=<that port>`,
  and `run-tab-cdp.mjs` `--origin http://localhost:<that port>`, so they
  drive this pair and not another folder's 5173. The backend port 3333 is
  shared: while one pair's backend holds it, every folder's vite sends sim
  calls there, so one folder runs live sims at a time. Run one recorder at a
  time, and stop it and its shell before starting the next.
- **Layout gate and `pnpm tab-review`.** Each starts its own server on a free
  port from the pair's own `dist/`. Build `dist/` with `--build`, or later
  with `make -C <pair>/vendor/tbc-new-fork dist/tbc/.dirstamp`.
  Without `dist/`, the layout gate skips. Leave `TBC_FORK_PORT` unset: when it
  is set, both reuse the server on that port, which may serve another
  folder's fork.

## Land it on dev

The merge into `dev` runs from the main folder, and only when the owner asks
(`AGENTS.md` § Commits and merges). The pair stays in place until the merge
prints `merged`; then the agent that ran the merge removes it (§ Remove it).
The owner does not.

0. **Ask about other threads.** Run `t3_thread_search` with the branch name.
   Any match that is a thread other than yours or the one that sent you, is
   not archived, and has this branch as its `branch` is working on this
   branch. For each one, stop and ask the
   owner before you merge, naming the thread by its `link`. Done when you
   have checked every match and the owner has answered for each one you
   found. With no T3 tools, return
   `NEEDS_JUDGMENT: no T3 tools to check other threads`.
1. **Pair folder: run the layout gate, then commit.** Run
   `pnpm layout-gate:check` in the pair. A green run that prints
   `Advanced the baseline` has rewritten
   `data/wowsims-fork-layout.lock.json`. Commit it with everything else
   on both branches (§ Work in it says how). Done when
   `git -C <pair> status --porcelain` and
   `git -C <pair>/vendor/tbc-new-fork status --porcelain` print nothing.
2. **Main folder: merge the fork side.** Skip this when the pair has no fork
   commits. Check that `git -C vendor/tbc-new-fork branch --show-current`
   prints the fork lock's `branch`, then merge the pair's fork branch into
   it: `git -C vendor/tbc-new-fork merge <fork-branch>`. Do this before the
   main branch merges into `dev`, so the fork commit the lock names holds
   every pair's fork work. A pair made with `--fork-detached` that has fork
   commits puts them on a branch first
   (`git -C <pair>/vendor/tbc-new-fork switch -c <branch>`). Done when
   `git -C vendor/tbc-new-fork rev-parse HEAD` prints the `commit` that the
   pair's `data/wowsims-fork.lock.json` names. When it prints another commit
   (the merge was not a fast-forward), take the older route below.
3. **Main folder, on `dev`: merge.** Run `pnpm merge-to-dev <main-branch>`.
   Done when it prints `merged <main-branch> -> dev`. Add `--check-only` to
   run the checks without merging. When step 3, with or without
   `--check-only`, prints `Advanced the baseline`, the pair's tab source
   changed after step 1: commit the lock there and run step 3 again.

What step 3 does (full list: `scripts/merge_to_dev.py`, "Named branch"):

- Verify, the review and ticket check, and the layout gate run in the pair,
  so they read the pair's fork, lock, review file and tickets.
- If `dev` has commits the branch lacks, it first runs `git merge dev` in
  the pair. After that, `dev` is an ancestor of the branch, so the merge into
  `dev` produces exactly the branch's tree: the checks ran on the tree that
  `dev` gets. That merge commit stays on the branch even when a later check
  fails.
- In the main folder, dirty files block the merge only when the merge writes
  them or when they are staged. Other dirty files, tracked or untracked,
  stay as they are.
- `--check-only` does not merge `dev` into the branch. When `dev` is ahead,
  it checks the branch's tip and prints a note saying so.

The live tests of step 3 and their commands are in
`docs/reviews/feat-merge-to-dev-arg.md` § Live tests. Real merges into
`dev` have used it since 2026-11-19 (`chore/344-pr-prep`, `d421134f`).

**When `git merge dev` conflicts in the pair,** step 3 aborts that merge,
leaves the pair as it was, and stops. For an ordinary conflict, run
`pnpm wt:sync <name>`, resolve the conflict as § Work in it says, and run
step 3 again.

**When `dev` has a new fork pin** and step 3 refuses for it, take the
older route below. A new pin means the `commit` in
`data/wowsims-fork.lock.json` on `dev` differs from the one at the
branch's merge base; a change to `pushed` or `_comment` alone is not
one. Step 3 refuses, before it merges anything, when `dev` has a new pin
and one of these holds (`fork_pin_problem` in `scripts/merge_to_dev.py`):

- The branch changed the lock too, as a pair that re-pinned does. The
  lock's `commit` and `_comment` lines then conflict (temp-repo test
  2026-10-10, `docs/reviews/feat-worktree-pair.md` WD7; the repo has no
  merge driver for the lock).
- The branch's worktree has a fork (`vendor/tbc-new-fork`). Merging
  `dev` would succeed, but the fork worktree stays on the old commit, so
  the fork gates in the pair's verify would fail (a reading of
  `scripts/_fork_gate.py`, untested).

A branch in a worktree with no fork that did not change the lock gets
`dev`'s new pin with no conflict and has no fork to go stale, so step 3
merges it as usual (`python scripts/check_merge_to_dev.py`, the
`check_fork_pin_refusal_*` checks).

The older route keeps the main folder on `dev` (`docs/workflow.md`
§ The loop, step 1): the merge of `dev` and the re-pin happen in the pair.
Its git steps, and `merge_to_dev.py <main-branch> --no-verify`, ran in
temp repos with this repo's hooks on 2026-11-29
(`docs/reviews/chore-main-folder-stays-on-dev.md` § Live tests; the `pnpm`
commands in step 3 did not run there):

1. **Main folder: merge the fork side**, as in step 2 above, if not done.
   Here that merge is usually not a fast-forward. Done when it succeeds; its
   HEAD is the commit step 3 pins.
2. **Pair folder: merge `dev`.** Run `pnpm wt:sync <name>` (§ Work in it).
   If the lock's lines conflict, keep `dev`'s `commit` and both `_comment`
   sentences, then finish the merge with
   `pnpm wt:commit <name> -a --no-edit`.
3. **Pair folder: re-pin.** Bring the pair's fork to the merged fork commit
   from step 1:
   `git -C <pair>/vendor/tbc-new-fork merge --ff-only <lock-branch>`, where
   `<lock-branch>` is the fork lock's `branch`. Then read the lock's
   `_comment` history, set `commit` to the pair fork's HEAD, append a dated
   sentence to `_comment`, run `pnpm -C <pair> sim-implemented-effects:generate`
   and `pnpm -C <pair> verify`, and commit on the branch in the pair.
4. **Main folder, on `dev`: merge.** Run `pnpm merge-to-dev <main-branch>`,
   as in step 3 above. After step 2, `dev` is an ancestor of the branch, so
   the fork-pin refusal does not fire. If `dev` gets another new pin first,
   start again from step 1.

Between the fork-side merge and the merge into `dev`, the fork gates exit 2
in the main folder while it is on `dev`, because `dev`'s lock still names
the old fork commit. Step 3 runs its checks in the pair, so this does not
stop it (a reading of `merge_to_dev.py`, untested).

## Remove it

Run § Land it on dev step 0 again first. Another thread can commit after
the merge.

```
pnpm wt:unpair <name>
```

**Send it as plain text.** In Claude Code, send `pnpm wt:unpair <name>` as
the whole call: no `-C`, no `cd … &&`, no `; echo`; the tool result gives
the exit code. Only that text matches `pnpm wt:unpair *` in
`sandbox.excludedCommands` of `~/.claude_router/settings.json` (added
2026-11-21), so only it runs outside the sandbox. Any other form runs
inside, where `.git/worktrees` is read-only: unpair can remove the fork half
and then stop on `.git/worktrees/<name>` with `Read-only file system` or
`Device or resource busy`. After that error, send two more plain calls:
`git worktree remove <parent of the main checkout>/tbc-wt/<name>` (also
excluded), then `pnpm wt:unpair <name>` again, which deletes the unpair mark.

Run it from any checkout of this repo but the pair it removes: it finds the
main checkout itself and refuses to run from inside that pair. Without
`--force` it refuses when:

- either worktree has uncommitted or untracked files;
- either worktree has ignored files that pair setup did not write, such as
  `.scratch/` stage records or a folder added under `vendor/`;
- either worktree is detached at a commit no branch contains;
- a folder sits at the pair's main or fork path that git does not register
  as a worktree, and either no earlier unpair of this pair started removing
  it or the folder holds its own `.git` folder (a separate clone); with
  `--force`, unpair deletes it as a leftover;
- on Windows only, a running process has its program inside the pair or
  names the pair on its command line, such as `tsc.exe` under
  `node_modules` or the backend `wowsimtbc.exe`. It lists each one with its
  pid. With `--force`, it lists them and goes on. On Linux the process list
  is not read (`running_processes` in `scripts/worktree_pair.py`), so stop the
  pair's servers before you unpair.

Even with `--force`, it refuses a locked worktree, and a pair with another
worktree registered inside it (such as a second fork worktree under
`vendor/`; remove that one first with `git worktree remove`). Both checks run
before either half is removed. Before removing anything, unpair copies the
pair's agent run logs (`.scratch/agent-runs/`, written by the run-log hook)
into the main checkout's.

**Other worktrees.** `pnpm wt:cleanup` lists every worktree of this repo:
its branch, whether `dev` contains it, whether `git status` is clean, and
the gitignored files under `.scratch/` it holds, such as agent reports.
It changes nothing, and it ends with a `pnpm wt:cleanup --remove <names>`
line naming every worktree it may remove; T3's worktrees are left out of
that line unless the list ran with `--include-t3`. A name is a
worktree's folder name, or its path when two share a folder name.
`--remove` acts only on the worktrees named after it, because no check
can tell that a session has finished with a worktree: the person who
knows which sessions are done picks the names. For each one it copies
those files to `.scratch/worktree-archive/<folder name>/` in the main
checkout, then runs `git worktree remove`. Even when named, it keeps a
worktree that is dirty or not merged into `dev`, the main checkout, the
worktree that holds `dev`, pairs (it names the `pnpm wt:unpair` command
for each) and T3's worktrees under `~/.t3/worktrees`, because a T3 thread
may still use one; `--include-t3` lets a named one go too. The full list
of what it keeps is `keep_reason` in `scripts/worktree_cleanup.py`.

Remove pairs only with `pnpm wt:unpair`. On its own, `git worktree remove`
drops the registration and then leaves a pair's main folder half-deleted
("Directory not empty", every live run on 2026-10-10). The script deletes
what git leaves behind only once git has dropped the registration, and only
after it checks that no link inside the pair points out of it.

**When unpair stops part-way.** On Windows, a file that some process holds
open stops the delete (Linux deletes files that are open), and git may already have dropped that half's registration. The
process check above misses a process whose program is outside the pair and
whose command line does not name it, such as a shell or vite started inside
it. It probably also misses an elevated process when unpair runs in a shell
that is not elevated (hypothesis, untested). Unpair then prints the files
that are still there and the command to rerun, and stops. Stop the process
that holds them, then run that command; it finishes the removal. It is
`pnpm wt:unpair <name>`, with `--force` only when the stopped run had it.
This works because unpair writes a mark, `.git/tbc-wt-unpair/<name>` in
the main checkout, after its work checks pass (or `--force` skips them) and
before it removes anything. It deletes the mark when the pair is gone, and
when a run stops while git still registers every half that is left. A
rerun deletes an unregistered folder at the pair's paths only while that
mark exists. A half that git still registers gets the full work checks
again.

Live timings for one pair (2026-10-10, `--fork-detached --build`): main
worktree 3 s, fork worktree 2 s, `pnpm install` 7 s with a warm store,
`npm ci` 24 s, `make proto` 28 s, `make go-to-ts` 20 s, build 104 s; 188 s in
all. The other live runs are in `docs/reviews/feat-worktree-pair.md` § Live
tests.

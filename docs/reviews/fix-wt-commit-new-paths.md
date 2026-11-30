# Pre-merge review — fix/wt-commit-new-paths

Range: `dev...fix/wt-commit-new-paths` from `a39e4859`: `d402b7c0` (the
fix), `6541f922` (review fixes), `8066a854` (doc wording). Files:
`scripts/worktree_pair.py`, `scripts/check_worktree_pair.py`,
`docs/agents/paired-worktrees.md`.

What the branch is for: `pnpm wt:commit` could not commit a new file. `-a`
skips untracked files, `-- <path>` failed with "pathspec did not match", and
`git -C <pair> add` fails on `index.lock` in the sandbox. A pre-merge review
hit this with `docs/reviews/chore-tab-test-trim.md` in the pair
`tab-test-trim`. The orchestrating session asked for: when paths follow
`--`, run `git add -- <paths>` in the pair before the commit, keep the
security reasoning (the command runs outside the sandbox), and check that a
path outside the pair is refused.

The branch changes `scripts/`, which is not in `TOOLING_PATHS`, so it gets
this product review (as `fix-801-plain-worktree-merge.md` did), plus a
`writing-for-agents` pass on the doc lines.

## What changed

- `scan_commit_args` walks the arguments once and returns the refusal or the
  index of the `--` that starts the paths. A message may itself be `--`
  (`-m -- -- a.txt`), so `git_args.index("--")` would pick the wrong one.
  `commit_args_problem` keeps its signature as a wrapper.
- `commit_in_pair` runs `git -C <pair> add -- <paths>` after every existing
  check, and returns git's code if the add fails. git refuses a path outside
  the pair ("outside repository"), behind a symlinked folder ("beyond a
  symbolic link"), and an ignored file.
- `-a`/`--all` with paths is refused before anything runs (finding A1).
- `docs/agents/paired-worktrees.md` § Work in it says a new file goes after
  `--`.

## Adversarial

One fresh Opus `general-task`, told to break the security reasoning and the
separator walk. Full report (gitignored, in the pair):
`.scratch/agent-reports/2026-11-29-general-task-wt-commit-add-adversarial-review.md`.

No security finding. In temp repos it tried absolute paths, `../..`, paths
into the main checkout, symlinked folders, `:(top)`, `:/`, `:(glob)`,
`:(attr:...)`, `:(literal)../..`, `.git`, ignored files, symlinked files (they
commit the link text, mode 120000) and a fake nested repo (a gitlink). Every
outside case failed with nothing staged, and no object in the pair held the
outside file's content. The add widens nothing the earlier wt:commit review
accepted: git config defines no clean filter, `.git/config` is read-only in
the sandbox, and `post-index-change` lives beside the already-accepted
`pre-commit` hook.

Findings:

- **A1 (low).** `-a -m x -- a.txt` added a.txt, then git refused the commit
  ("paths with -a does not make sense"), leaving a.txt staged where the
  sandbox cannot unstage it.
- **A2 (low).** The doc said wt:commit adds "those paths, and only those",
  but a pathspec like `':!a.txt'` or a folder adds everything it matches.
- **A3 (low, test).** Nothing checked that only the named path is added.
- **A4 (low, test).** The code comment claimed ignored files are refused;
  nothing tested it.

## Disposition

| ID  | Axis        | Disposition | Ticket / note                                                                                                              |
| --- | ----------- | ----------- | -------------------------------------------------------------------------------------------------------------------------- |
| A1  | Adversarial | fixed       | `-a`/`--all` with paths cases in `check_commit_allows_only_listed_flags` (6541f922); fail on d402b7c0                      |
| A2  | Adversarial | fixed       | doc and code comment say the add takes what the paths match (6541f922, 8066a854)                                           |
| A3  | Adversarial | fixed       | `git status --porcelain` must be `?? other.txt` after the first commit (6541f922); fails when the add is `git add -A`      |
| A4  | Adversarial | fixed       | ignored-file case in `check_commit_adds_new_paths_after_double_dash` (6541f922); fails when the add is `git add -f -- ...` |

## Fix check

A fresh Sonnet `discrete-task` ran the HEAD tests in temp copies of
`scripts/` (GLM's key had expired: 401). The temp dir is not a git
checkout, so one older check (`commit with no name`) fails in every temp
run, the unchanged HEAD control included; it is ignored below.

| Code under test                   | Result                                                                                                  |
| --------------------------------- | ------------------------------------------------------------------------------------------------------- |
| `a39e4859` (dev)                  | new-file FAILs (`committing a new file named after -- gave rc=1`, ...) and the `-a`/`--all` FAILs, rc=1 |
| `d402b7c0` (first fix)            | only the `-a`/`--all` FAILs, rc=1                                                                       |
| HEAD with `git add -A`            | `only the named path may be added, got status 'A  other.txt'`, rc=1                                     |
| HEAD with `git add -f -- <paths>` | `an ignored file must not be added, got rc=0`, rc=1                                                     |
| HEAD, in the pair                 | `worktree_pair.py checks ok (35 checks)`, rc=0                                                          |

The separator case was checked by hand: with
`paths = git_args[git_args.index("--") + 1:]` the new check returns
`['a message of -- must not be read as the path separator, got rc=128']`.

## Checks

```
node --version; pnpm verify   (in the pair, at 6541f922)
v22.23.2
...
worktree_pair.py checks ok (35 checks)
...
gates: 1549 ran, 0 skipped
layout: skipped -- tab layout source unchanged since the last green run
rc=0
```

That run left no pass stamp, because the doc-wording commit landed while it
ran; `pnpm merge-to-dev` runs the gates again on the final tip.

## Notes

- The pair folder could be swapped for a symlink between the folder check
  and the add; that was already true for the commit.
- Hard links to read-denied files inside the pair: unverified. `-a` on a
  tracked file had the same exposure before this branch.

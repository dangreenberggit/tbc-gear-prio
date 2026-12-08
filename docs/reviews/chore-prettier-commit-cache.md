# Pre-merge review — chore/prettier-commit-cache

Diffed against: our repo `dev...HEAD` (`dev` = `8a03f8a3`). The fork is not
touched.

What the branch is for: C12 of the merge-run cuts. The commit hook's
prettier deleted prettier's cache, so the first `pnpm format:check` after
every commit took about 23 s instead of about 3 s (round 2 Notes of
`docs/reviews/chore-fast-gates.md`). The coordinator asked on 2026-12-08:
"add `--cache` to the prettier command in `.lintstagedrc`", under the
owner's approval of the merge-run cuts.

Reviewer report (gitignored, orchestrating checkout):
`.scratch/agent-reports/2026-12-08-general-task-prettier-cache-review.md`.

## What changed

| Piece | Change                                                                                                                                                                                                                                                                                       |
| ----- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C12   | `.lintstagedrc` runs `prettier --cache --ignore-unknown --write`, so the hook keeps `node_modules/.cache/prettier/.prettier-cache`. Prettier deletes that file when run without `--cache` or `--cache-location` (`node_modules/prettier/internal/legacy-cli.mjs:6601-6605`, prettier 3.9.6). |

## Check output

`node --version` printed v22.23.2 in every shell.

- Before: after the hook's old command, `prettier --ignore-unknown --write <file>`, the cache file was gone and `pnpm format:check` took 23.34 s, then 2.77 s.
- After: the first `pnpm format:check` after the real commit of this change took 2.71 s, with the cache file present.
- `pnpm verify` on `4fff837a`: rc=0, `gates: 332 ran, 0 skipped`, total 155.9 s.
- Reviewer probes, using the hook's exact command:
  - unformatted new content was rewritten;
  - a change of the same size and modified time was caught;
  - adding and removing a `.prettierrc` caused a rewrite each time;
  - a `--cache --check` run followed by the write was safe.
- The cache compares file content and an options hash (prettier version, node version, resolved options): `legacy-cli.mjs:5936-5942`, `:5980-5987`.

## Findings

- **N1 (review note).** `package.json` `"format": "prettier --write ."` also
  runs without `--cache`, so a manual `pnpm format` still deletes the cache.

## Disposition

| ID  | Axis   | Disposition | Ticket / note                                                                                                                            |
| --- | ------ | ----------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| N1  | review | wontfix     | Not asked for. `pnpm format` is a manual whole-repo rewrite and is not part of the commit or merge flow, so it does not cost merge runs. |

## Notes

- Merging does not need the owner (reviewer): the change is the one line
  asked for. It adds no flow, default, API or dependency, and it weakens no
  check: the hook formats files, and `format:check` in verify is unchanged.
- Nothing reads the hook's command text: `.githooks/pre-commit:43` runs
  lint-staged, which reads the config file.

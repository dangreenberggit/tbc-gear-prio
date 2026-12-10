Status: closed
Type: task
Origin: owner, 2026-12-10, in chat: ""out of date" is poor wording. the issue isn't the date, it's that the simmed results don't match new settings"; then "q4: yes thats good" (the text below) and "q3: ok" (retake `stale.png` for the PR)
Blocks: none
Blocked by: none
Related: 912

# The tab's settings-changed notice says "out of date"

After a run, changing gear or settings shows this notice
(`assets/locales/en/upgrades.json:48-49` in the fork):

> **settings changed since this ranking — results may be out of date** Run again to rank with the current settings.

Nothing about it is time: the notice shows while the page's inputs or the
tab's run settings differ from the ones the ranking was simmed with, and
goes away when they match again (`ui/features/upgrades/hooks/useRunStale.ts:14`,
`ui/features/upgrades/model/run_inputs.ts:15-35`).

## Done means

- The bold sentence reads exactly `These results were simmed with different settings.`
  The second sentence stays `Run again to rank with the current settings.`
- Internal names (`stale`, `StaleNotice`, `useRunStale`, `upgrades-stale`) stay.
- `.scratch/pr-demo/stale.png` is retaken with the new text, framed like the
  other stills, for the owner to use on `pr.md:46` in place of
  `3-out-of-date.mp4`.
- The PR branches `upgrades-tab-pr` and `upgrades-tab-pr-clean` on
  dangreenberggit/tbc-new carry the change.

Merged to `dev` 2026-12-10 in 17a2a5b6 (fork 7fa8e7f60 on
`feat/upgrades-tab-react`, pushed to origin), reviewed in
`docs/reviews/fix-914-notice-wording.md`.

Closed 2026-12-10: both PR branches on dangreenberggit/tbc-new carry the new
text, pushed as `upgrades-tab-pr` 8c13e68d8 (feat merged in, no conflicts) and
`upgrades-tab-pr-clean` 376e7f080 (rebuilt; only commit 1's locale line
changed). Report:
`.scratch/agent-reports/2026-12-10-general-task-pr-rebuild-after-914.md`.

Verified by: tbc-new-fork@376e7f080; `git -C vendor/tbc-new-fork show upgrades-tab-pr-clean:assets/locales/en/upgrades.json | grep -n '"stale"'`; `docs/reviews/fix-914-notice-wording.md`

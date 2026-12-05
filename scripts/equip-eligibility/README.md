# Equip-eligibility exporter

Runs the fork's own `canEquipItem` over the fork's `assets/database/db.json`
and writes, per spec, every item id that spec can equip. The output is
`data/equip-eligibility.json`, which `scripts/assemble_universe.py` reads
instead of re-implementing the equip rules. A hand-written copy of
`canEquipItem` drifted and offered a rogue a two-handed sword the gear picker
refuses (ticket 301). `pnpm equip-eligibility:check`
(`scripts/check_equip_eligibility.py`, part of `pnpm verify`) type-checks it
with the fork's `tsc` and `tsconfig.json` here, re-runs it at the pinned fork
commit and diffs the result against the committed file.

These files lived in the fork at `ui/features/upgrades/tools/` until
2026-12-05. They moved here so the wowsims pull request does not carry them.

## Why the harness exists

`ui/sim/proto/items.ts` cannot be imported under plain Node as it is: some
modules in its import graph touch browser globals when they load (such as
`localStorage`), or import the Vite-only `virtual:i18next-loader`. The
exporter reads none of that.

- `headless.mts` installs inert stand-ins for `localStorage`,
  `sessionStorage`, `window` and `document`.
- `hooks.mjs` resolves `virtual:i18next-loader` to an empty module;
  `register.mjs` registers it with Node.

## Run it

The working directory must be the fork root, for two reasons. The exporter
reads `assets/database/db.json` and the fork's HEAD from it. And tsx resolves
the `@sim` and `@generated` imports from the `paths` in the `tsconfig.json` of
the directory it runs in; from anywhere else the import fails with
`ERR_MODULE_NOT_FOUND`. From this repo's root:

```sh
(cd vendor/tbc-new-fork && node --import "file://$PWD/../../node_modules/tsx/dist/loader.mjs" --import ../../scripts/equip-eligibility/register.mjs ../../scripts/equip-eligibility/export_equip_eligibility.mts ../../data/equip-eligibility.json)
```

Output is deterministic apart from `generatedFrom.commit`: spec names sorted,
ids sorted ascending, LF endings. Each spec's ids are on one line, because the
file holds about 79k ids and a line per id would cost a megabyte.

/**
 * The pool sizes the desktop gate's eligible counts are derived from
 * (`data/desktop-gate/pool-cells.json`), checked against the fork's pool.
 *
 * `scripts/check_desktop_tab.py` GATED derives `pool_cap` and
 * `expected_eligible` from these cells, and `check_desktop_tab_verdict.py`
 * checks it does. This suite closes the loop: a fork change that moves a
 * gated pool fails here, in `pnpm verify`, not at the next hand run of the
 * desktop gate (ticket 884). `include` is the whole pool; `exclude` is the
 * pool less the items that drop only in heroic five-man dungeons, which the
 * Sources dialog starts unticked. Skips when the fork clone is absent.
 */

import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { forkPresent, importForkUpgrades } from "./fork-engine-harness.js";

type Cell = { exclude: number; include: number };

const cellsPath = join(
  dirname(fileURLToPath(import.meta.url)),
  "../../../data/desktop-gate/pool-cells.json"
);
const cells = (
  JSON.parse(readFileSync(cellsPath, "utf8")) as {
    cells: Record<string, Cell>;
  }
).cells;

type DropSource = { source: { oneofKind: string; drop?: unknown } };
type DbPool = {
  dbPoolFor(spec: string, phase: number): { itemId: number }[];
  testItem(id: number): { sources: DropSource[] } | undefined;
};
type ItemSources = { isHeroicFiveManDrop(drop: unknown): boolean };

describe.skipIf(!forkPresent)("desktop-gate pool cells", () => {
  it.each(Object.entries(cells))(
    "%s matches the fork's pool",
    async (name, cell) => {
      const [{ dbPoolFor, testItem }, { isHeroicFiveManDrop }] =
        await Promise.all([
          importForkUpgrades<DbPool>("../testing/db_pool.ts"),
          importForkUpgrades<ItemSources>("../utils/item_sources.ts"),
        ]);
      const heroicFiveManOnly = (id: number) => {
        const sources = testItem(id)?.sources ?? [];
        return (
          sources.length > 0 &&
          sources.every(
            (s) =>
              s.source.oneofKind === "drop" &&
              isHeroicFiveManDrop(s.source.drop)
          )
        );
      };
      const [spec, phase] = name.split("-p") as [string, string];
      const pool = dbPoolFor(spec, Number(phase));
      expect({
        exclude: pool.filter((e) => !heroicFiveManOnly(e.itemId)).length,
        include: pool.length,
      }).toEqual(cell);
    }
  );
});

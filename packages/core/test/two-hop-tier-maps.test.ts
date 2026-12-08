import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, it } from "vitest";

const root = join(dirname(fileURLToPath(import.meta.url)), "../../..");
const wowsimsDbPath = join(root, "vendor/wowsims/db.json");
const hasWowsimsVendor = existsSync(wowsimsDbPath);

type WowsimsDbItem = { id: number; setId?: number };

function loadWowsimsDbItems(): WowsimsDbItem[] {
  if (!hasWowsimsVendor) return [];
  const db = JSON.parse(readFileSync(wowsimsDbPath, "utf8")) as {
    items?: WowsimsDbItem[];
  };
  return [...new Map((db.items ?? []).map((it) => [it.id, it])).values()];
}

// Every spec, not only ret: the token map is the one list of a spec's tier
// pieces the builder reads (ticket 609), and data/two-hop/tier-exchange.json,
// which the Upgrades tab bundles, is built from it. A piece db.json puts in one
// of the spec's sets but the map lacks would ship without its token source.
const tierSets = JSON.parse(
  readFileSync(join(root, "data/two-hop/tier-sets.json"), "utf8")
) as Record<string, unknown>;
const tierSpecs = Object.entries(tierSets).filter(
  (kv): kv is [string, { setId: number }[]] => Array.isArray(kv[1])
);
const dbItems = loadWowsimsDbItems();

it("tier-sets.json names every DPS spec", () => {
  const registry = JSON.parse(
    readFileSync(join(root, "packages/core/src/spec-registry.json"), "utf8")
  ) as { specs: Record<string, unknown> };
  expect(tierSpecs.map(([spec]) => spec).sort()).toEqual(
    Object.keys(registry.specs).sort()
  );
});

for (const [spec, sets] of tierSpecs) {
  it.skipIf(!hasWowsimsVendor)(
    `wowsims db setIds match the two-hop ${spec} tier map`,
    () => {
      const setIds = new Set(sets.map((s) => s.setId));
      const fromDb = dbItems
        .filter((it) => it.setId != null && setIds.has(it.setId))
        .map((it) => it.id)
        .sort((a, b) => a - b);
      const tokens = JSON.parse(
        readFileSync(join(root, `data/two-hop/${spec}-tokens.json`), "utf8")
      ) as { entries: { pieceId: number }[] };
      const fromTwoHop = tokens.entries
        .map((e) => e.pieceId)
        .sort((a, b) => a - b);
      expect(fromDb).toEqual(fromTwoHop);
    }
  );
}

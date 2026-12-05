import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve as resolvePath } from "node:path";

import { installBrowserShims } from "./headless.mjs";

installBrowserShims();

// These modules touch browser globals when they load, so they must be imported after installBrowserShims().
const { PlayerSpecs } = await import("@sim/player/specs");
const { UIDatabase } = await import("@generated/proto/ui");
const { canEquipItem } = await import("@sim/proto/items");

const ANY_SLOT = undefined;

const FORK_ROOT = process.cwd();

function readForkCommit(): string {
  return execFileSync("git", ["rev-parse", "HEAD"], {
    cwd: FORK_ROOT,
    encoding: "utf8",
  }).trim();
}

function isPlayerSpec(value: unknown): boolean {
  const v = value as { specID?: unknown; canDualWield?: unknown } | null;
  return (
    v != null &&
    typeof v.specID === "number" &&
    typeof v.canDualWield === "boolean"
  );
}

function serialize(payload: {
  _comment: string;
  generatedFrom: Record<string, string>;
  itemCount: number;
  specs: Record<string, number[]>;
}): string {
  const lines = [
    "{",
    `  ${JSON.stringify("_comment")}: ${JSON.stringify(payload._comment)},`,
    `  ${JSON.stringify("generatedFrom")}: ${JSON.stringify(payload.generatedFrom, null, 4).split("\n").join("\n  ")},`,
    `  ${JSON.stringify("itemCount")}: ${payload.itemCount},`,
    `  ${JSON.stringify("specs")}: {`,
  ];
  const names = Object.keys(payload.specs);
  names.forEach((name, i) => {
    const comma = i === names.length - 1 ? "" : ",";
    lines.push(
      `    ${JSON.stringify(name)}: [${payload.specs[name].join(",")}]${comma}`
    );
  });
  lines.push("  }", "}", "");
  return lines.join("\n");
}

async function main(): Promise<void> {
  const dbPath = resolvePath(FORK_ROOT, "assets/database/db.json");
  const raw = JSON.parse(readFileSync(dbPath, "utf8"));
  const db = UIDatabase.fromJson(raw, { ignoreUnknownFields: true });

  const entries = (Object.entries(PlayerSpecs) as [string, unknown][])
    .filter(([, value]) => isPlayerSpec(value))
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));

  if (entries.length === 0)
    throw new Error(
      "no PlayerSpecs entries matched the spec shape -- has PlayerSpecs changed?"
    );
  if (db.items.length === 0) throw new Error("db.json parsed to zero items");

  const specNames = entries.map(([name]) => name);
  const specs: Record<string, number[]> = {};
  for (const [name, value] of entries) {
    const spec = value as Parameters<typeof canEquipItem>[1];
    const ids: number[] = [];
    for (const item of db.items) {
      if (canEquipItem(item, spec, ANY_SLOT)) ids.push(item.id);
    }
    ids.sort((a, b) => a - b);
    specs[name] = ids;
  }

  const payload = {
    _comment:
      "GENERATED -- do not hand-edit. Per-spec equip eligibility computed by " +
      "canEquipItem over assets/database/db.json. Regenerate with the exporter at " +
      "scripts/equip-eligibility/export_equip_eligibility.mts.",
    generatedFrom: {
      commit: readForkCommit(),
      source: "ui/sim/proto/items.ts canEquipItem over assets/database/db.json",
    },
    itemCount: db.items.length,
    specs,
  };

  const outPath = process.argv[2];
  if (!outPath)
    throw new Error("usage: export_equip_eligibility.mts <output-json-path>");
  writeFileSync(outPath, serialize(payload), { encoding: "utf8" });

  const counts = specNames.map((n) => `${n}=${specs[n].length}`).join(" ");
  process.stderr.write(
    `equip eligibility: ${specNames.length} specs, ${db.items.length} items\n${counts}\n`
  );
}

await main();

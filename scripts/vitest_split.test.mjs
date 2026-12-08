import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { expect, it } from "vitest";
import { PIPELINE_TESTS } from "../vitest.config.ts";

const root = fileURLToPath(new URL("..", import.meta.url));

it("the pipeline list names only files that exist", () => {
  const named = PIPELINE_TESTS.filter((entry) => !/[*?{(]/.test(entry));
  expect(named.length).toBeGreaterThan(0);
  expect(named.filter((path) => !existsSync(root + path))).toEqual([]);
});

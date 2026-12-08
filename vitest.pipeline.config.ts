import { defineConfig } from "vitest/config";
import base, { BASE_EXCLUDE, PIPELINE_TESTS } from "./vitest.config";

export default defineConfig({
  ...base,
  test: { ...base.test, include: PIPELINE_TESTS, exclude: BASE_EXCLUDE },
});

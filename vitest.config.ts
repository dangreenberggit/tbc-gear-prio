import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The fork's own path aliases, so a test here can import the ported engine
// under `ui/features/upgrades/model/` and the upstream modules it reaches. The
// source of truth is `UI_ALIASES` in vendor/tbc-new-fork/vite.config.mts (also
// its tsconfig.json `paths`); add an entry here when upstream adds one there.
const forkUi = (dir: string): string =>
  fileURLToPath(new URL(`./vendor/tbc-new-fork/ui/${dir}`, import.meta.url));

/**
 * Tests of the old CLI pipeline and web app. `pnpm test:pipeline` runs them on
 * demand; the default run, and so `pnpm verify`, leaves them out. Files are
 * named one by one so that a new test runs in verify unless it is added here.
 */
export const PIPELINE_TESTS = [
  "apps/web/**/*.{test,spec}.?(c|m)[jt]s?(x)",
  "packages/core/test/archetype-specs.test.ts",
  "packages/core/test/candidate-gems.test.ts",
  "packages/core/test/candidate-order.test.ts",
  "packages/core/test/cap-profile.test.ts",
  "packages/core/test/caps.test.ts",
  "packages/core/test/cli-shortlist.test.ts",
  "packages/core/test/cli-sim-runner.test.ts",
  "packages/core/test/compose.test.ts",
  "packages/core/test/content-hash.test.ts",
  "packages/core/test/cutoff.test.ts",
  "packages/core/test/dead-slots.test.ts",
  "packages/core/test/disclosure.test.ts",
  "packages/core/test/enchants.test.ts",
  "packages/core/test/ep-weights.test.ts",
  "packages/core/test/feral-form.test.ts",
  "packages/core/test/feral-preset.test.ts",
  "packages/core/test/full-sweep-recall.test.ts",
  "packages/core/test/gear-source.test.ts",
  "packages/core/test/individual-settings.test.ts",
  "packages/core/test/items-gems.test.ts",
  "packages/core/test/meta-repair.test.ts",
  "packages/core/test/meta.test.ts",
  "packages/core/test/migrate-gems.test.ts",
  "packages/core/test/offhand-disclosure.test.ts",
  "packages/core/test/one-hand-hold-out.test.ts",
  "packages/core/test/plausibility-report.test.ts",
  "packages/core/test/plausibility.test.ts",
  "packages/core/test/pool-file.test.ts",
  "packages/core/test/pool-hardening.test.ts",
  "packages/core/test/pool.test.ts",
  "packages/core/test/promise-pool.test.ts",
  "packages/core/test/rank-package-artifacts.test.ts",
  "packages/core/test/rank-package-thresholds.test.ts",
  "packages/core/test/rank-report.test.ts",
  "packages/core/test/rank.test.ts",
  "packages/core/test/report-events-fallback.test.ts",
  "packages/core/test/se.test.ts",
  "packages/core/test/set-bonus.test.ts",
  "packages/core/test/set-value.test.ts",
  "packages/core/test/share-link.test.ts",
  "packages/core/test/sim-runner.test.ts",
  "packages/core/test/slamaltman-offline.test.ts",
  "packages/core/test/slot-mapping.test.ts",
  "packages/core/test/slots.test.ts",
  "packages/core/test/spec-registry.test.ts",
  "packages/core/test/spec.test.ts",
  "packages/core/test/stats.test.ts",
  "packages/core/test/store-contract.test.ts",
  "packages/core/test/store.test.ts",
  "packages/core/test/synthetic-fixtures.test.ts",
  "packages/core/test/two-hander-clears-offhand.test.ts",
  "packages/core/test/view-gate.test.ts",
  "packages/core/test/view.test.ts",
  "packages/core/test/weapon-type-exclusion.test.ts",
];

export const BASE_EXCLUDE = [
  "**/node_modules/**",
  "**/dist/**",
  // Sibling agent worktrees under .scratch must not join the suite.
  "**/.scratch/**",
  "**/.claude/worktrees/**",
  // The fork clone ships no vitest. Any test file in there uses
  // `node:test`, which vitest collects, finds nothing in, and reports as
  // a passing file with zero tests — a green tick asserting nothing
  // (ticket 166). E-W3 exercises the fork's engine from this side.
  "**/vendor/**",
];

export default defineConfig({
  resolve: {
    alias: {
      "@sim": forkUi("sim"),
      "@generated": forkUi("generated"),
      "@worker": forkUi("worker"),
      "@ui-kit": forkUi("ui-kit"),
      "@features": forkUi("features"),
      "@app": forkUi("app"),
      "@specs": forkUi("specs"),
      "@i18n": forkUi("i18n"),
      // Not a file — the fork's Vite build materialises this specifier with
      // `vite-plugin-i18next-loader`, which vitest does not run. A test that
      // imports the fork's engine reaches it transitively (rank.ts -> items.ts
      // -> ui/sim/proto/database.ts -> i18n config) and the module graph dies
      // before the test body. The stub is empty on purpose; see its own header.
      // Scoped to a specifier nothing outside the vendored fork imports.
      "virtual:i18next-loader": fileURLToPath(
        new URL(
          "./packages/core/test/fork-virtual-i18next-loader.ts",
          import.meta.url
        )
      ),
    },
  },
  test: {
    passWithNoTests: true,
    // Several tests replay a full ranking sweep and take ~2-3 s on an idle
    // machine, which fits vitest's 5 s default with almost no room. Once
    // apps/web joined the suite the added parallel load pushed
    // synthetic-fixtures over that line intermittently — green on its own,
    // red inside `pnpm verify`. The budget is generous on purpose: it is
    // here to stop machine load being reported as a test failure, not to
    // accommodate a slow test, and a genuine hang still fails the run.
    testTimeout: 30_000,
    // The same budget for every hook, setup and teardown, whose default is
    // 10 s. A hook that loads the fork engine (db.json and the module graph)
    // takes ~3 s alone and ~6 s in a full run, and took longer than 10 s in
    // every run made while a second full run was going (ticket 858).
    hookTimeout: 30_000,
    exclude: [...BASE_EXCLUDE, ...PIPELINE_TESTS],
    coverage: {
      provider: "v8",
      reporter: ["text", "html"],
      // Reported, not thresholded — a global percentage gate manufactures
      // tautological tests to hit the number. See docs/workflow.md.
    },
  },
});

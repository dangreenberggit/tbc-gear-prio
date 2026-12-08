import { spawnSync } from "node:child_process";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  forkFreeChange,
  forkGuard,
  needsFork,
  OPT_OUT,
  setupGuard,
  skipGuard,
} from "./verify_fork_guard.mjs";

const SCRIPTS = dirname(fileURLToPath(import.meta.url));

describe("forkGuard", () => {
  it("lets verify run when the fork is present", () => {
    expect(forkGuard({ forkPresent: true, env: {} })).toBeNull();
  });

  it("refuses a local checkout with no fork and names pnpm wt:pair", () => {
    const refusal = forkGuard({ forkPresent: false, env: {} });
    expect(refusal).toContain("pnpm wt:pair");
    expect(refusal).toContain(OPT_OUT);
  });

  it("says how to move the branch to a pair, and that the opt-out keeps the setup check", () => {
    const refusal = forkGuard({ forkPresent: false, env: {} });
    // A branch checked out in this worktree cannot be checked out in a pair.
    expect(refusal).toContain("`git switch --detach`");
    expect(refusal).toContain("--fork-detached");
    expect(refusal).toContain("not the setup check");
  });

  it("lets GitHub Actions run without the fork", () => {
    expect(
      forkGuard({ forkPresent: false, env: { GITHUB_ACTIONS: "true" } })
    ).toBeNull();
  });

  it("lets the opt-out run without the fork", () => {
    expect(
      forkGuard({ forkPresent: false, env: { [OPT_OUT]: "1" } })
    ).toBeNull();
  });

  it("treats CI=true alone as a local run", () => {
    expect(
      forkGuard({ forkPresent: false, env: { CI: "true" } })
    ).not.toBeNull();
  });

  it("accepts only 1 as the opt-out value", () => {
    expect(
      forkGuard({ forkPresent: false, env: { [OPT_OUT]: "0" } })
    ).not.toBeNull();
  });
});

describe("needsFork", () => {
  it("says docs and agent tooling need no fork", () => {
    for (const path of [
      "AGENTS.md",
      "docs/workflow.md",
      "docs/reviews/fix-801.md",
      "packages/core/README.md",
      ".claude/skills/tdd/SKILL.md",
      ".claude/settings.json",
      ".agents/reviews/domain.md",
      ".scratch/carry-forward/issues/801-x.md",
    ]) {
      expect(needsFork(path), path).toBe(false);
    }
  });

  it("says the provenance records, code, data and config need the fork", () => {
    for (const path of [
      "docs/fork-provenance/engine.md",
      "docs/fork-provenance/data.md",
      "scripts/run_verify.mjs",
      "scripts/merge_to_dev.py",
      "packages/core/src/rank.ts",
      "data/wowsims-fork.lock.json",
      "package.json",
      ".githooks/pre-commit",
    ]) {
      expect(needsFork(path), path).toBe(true);
    }
  });
});

describe("forkFreeChange", () => {
  it("is true for a change made only of files that need no fork", () => {
    expect(forkFreeChange(["docs/a.md", ".claude/x.json"])).toBe(true);
  });

  it("is false when one file needs the fork", () => {
    expect(forkFreeChange(["docs/a.md", "scripts/x.py"])).toBe(false);
  });

  it("fails closed on an empty or unknown change", () => {
    expect(forkFreeChange([])).toBe(false);
    expect(forkFreeChange(null)).toBe(false);
  });
});

describe("forkGuard without the fork", () => {
  it("lets a branch that changes only docs and tooling run", () => {
    expect(
      forkGuard({ forkPresent: false, env: {}, changedPaths: ["docs/a.md"] })
    ).toBeNull();
  });

  it("names the files that need the fork, and not the others", () => {
    const refusal = forkGuard({
      forkPresent: false,
      env: {},
      changedPaths: ["docs/a.md", "scripts/x.py"],
    });
    expect(refusal).toContain("scripts/x.py");
    expect(refusal).not.toContain("docs/a.md");
    expect(refusal).toContain("pnpm wt:pair");
  });

  it("says why when the change could not be listed", () => {
    const refusal = forkGuard({
      forkPresent: false,
      env: {},
      changedPaths: null,
      changeError: "no local dev branch",
    });
    expect(refusal).toContain("no local dev branch");
    expect(refusal).toContain("pnpm wt:pair");
  });
});

describe("setupGuard", () => {
  it("passes a checkout with node_modules and every vendored file", () => {
    expect(setupGuard({ nodeModules: true, missingVendor: [] })).toBeNull();
  });

  it("names pnpm install when node_modules is missing", () => {
    const refusal = setupGuard({ nodeModules: false, missingVendor: [] });
    expect(refusal).toContain("pnpm install --frozen-lockfile");
    expect(refusal).not.toContain("restore");
  });

  it("names the restore for each vendored folder with a missing file", () => {
    const refusal = setupGuard({
      nodeModules: true,
      missingVendor: [
        "vendor/wowsims/db.json",
        "vendor/atlasloot/data-tbc.lua",
      ],
    });
    expect(refusal).toContain("vendor/wowsims/db.json");
    expect(refusal).toContain("pnpm run sync:wowsims:restore");
    expect(refusal).toContain("pnpm run sync:atlasloot:restore");
    expect(refusal).not.toContain("pnpm install");
  });
});

describe("skipGuard", () => {
  it("passes a local run with no skips", () => {
    expect(
      skipGuard({ pythonSkipCount: 0, vitestSkipCount: 0, env: {} })
    ).toBeNull();
  });

  it("fails a local run with a gate skip and names pnpm wt:pair", () => {
    const failure = skipGuard({
      pythonSkipCount: 2,
      vitestSkipCount: 0,
      env: {},
    });
    expect(failure).toContain("2 gate(s)");
    expect(failure).toContain("pnpm wt:pair");
  });

  it("fails a local run whose only skips are vitest tests", () => {
    expect(
      skipGuard({ pythonSkipCount: 0, vitestSkipCount: 1, env: {} })
    ).toContain("1 gate(s)");
  });

  it("lets GitHub Actions and the opt-out skip", () => {
    const skips = { pythonSkipCount: 1, vitestSkipCount: 2 };
    expect(skipGuard({ ...skips, env: { GITHUB_ACTIONS: "true" } })).toBeNull();
    expect(skipGuard({ ...skips, env: { [OPT_OUT]: "1" } })).toBeNull();
  });

  it("lets a run that forkGuard allowed without the fork skip", () => {
    expect(
      skipGuard({
        pythonSkipCount: 1,
        vitestSkipCount: 2,
        env: {},
        withoutFork: true,
      })
    ).toBeNull();
  });
});

// The unit tests above pass even if run_verify.mjs never calls the guards.
// These run the real driver in a temp checkout with a stub step.
// Stands in for vitest so the driver's `test` step runs without an install:
// it writes a JSON report with one skipped test, or no report at all.
const FAKE_VITEST = `import { writeFileSync } from "node:fs";
const arg = process.argv.find((a) => a.startsWith("--outputFile="));
if (process.env.FAKE_VITEST_MODE !== "no-report") {
  writeFileSync(arg.slice("--outputFile=".length), JSON.stringify({
    testResults: [{ name: "fake.test.ts", assertionResults: [
      { status: "skipped", fullName: "fake suite needs the fork" },
    ] }],
  }));
}
`;

function installFakeVitest(root) {
  const bin = join(root, "node_modules", ".bin");
  mkdirSync(bin, { recursive: true });
  writeFileSync(join(bin, "fake-vitest.mjs"), FAKE_VITEST);
  writeFileSync(join(bin, "vitest.cmd"), '@node "%~dp0fake-vitest.mjs" %*\r\n');
  writeFileSync(
    join(bin, "vitest"),
    '#!/bin/sh\nexec node "$(dirname "$0")/fake-vitest.mjs" "$@"\n',
    { mode: 0o755 }
  );
}

// What `pnpm install` and the two restores leave behind. The setup guard
// checks these before any step, so every case gets them unless it says not.
const SETUP = {
  "node_modules/.modules.yaml": "",
  "data/wowsims.lock.json": JSON.stringify({ files: { "db.json": {} } }),
  "vendor/wowsims/db.json": "{}",
  "data/atlasloot.lock.json": JSON.stringify({
    files: { "data-tbc.lua": {} },
  }),
  "vendor/atlasloot/data-tbc.lua": "",
};

function write(root, rel, text) {
  mkdirSync(dirname(join(root, rel)), { recursive: true });
  writeFileSync(join(root, rel), text);
}

function git(root, ...args) {
  const r = spawnSync(
    "git",
    ["-c", "user.name=t", "-c", "user.email=t@t", ...args],
    { cwd: root, encoding: "utf8" }
  );
  if (r.status !== 0) throw new Error(`git ${args.join(" ")}: ${r.stderr}`);
  return r.stdout;
}

/**
 * @param {{
 *   withFork: boolean,
 *   step?: string,
 *   steps?: "test",
 *   env?: Record<string, string>,
 *   omit?: string[],          // SETUP paths to leave out
 *   branchChanges?: string[], // when set: a git repo whose branch changes these
 *   uncommitted?: string[],   // untracked files left in that repo
 * }} opts
 */
function runDriver({
  withFork,
  step,
  steps,
  env: extraEnv = {},
  omit = [],
  branchChanges,
  uncommitted = [],
  emptyUntracked = [],
  baseFiles = {},
  branchMoves = [],
}) {
  const root = mkdtempSync(join(tmpdir(), "tbc-fork-guard-"));
  try {
    mkdirSync(join(root, "scripts"));
    for (const f of [
      "check_merge_ready.py",
      "run_verify.mjs",
      "verify_cache.mjs",
      "verify_fork_guard.mjs",
      "verify_summary.mjs",
    ]) {
      copyFileSync(join(SCRIPTS, f), join(root, "scripts", f));
    }
    for (const [rel, text] of Object.entries(SETUP)) {
      if (!omit.includes(rel)) write(root, rel, text);
    }
    if (withFork)
      mkdirSync(join(root, "vendor", "tbc-new-fork"), { recursive: true });
    if (steps === "test") installFakeVitest(root);
    writeFileSync(
      join(root, "package.json"),
      JSON.stringify({
        type: "module",
        scripts:
          steps === "test"
            ? { "verify:steps": "pnpm run test" }
            : { "verify:steps": "pnpm run stub", stub: step },
      })
    );
    if (branchChanges) {
      write(root, ".gitignore", "node_modules/\nvendor/\nstep-ran.txt\n");
      for (const [rel, text] of Object.entries(baseFiles))
        write(root, rel, text);
      git(root, "init", "-q", "-b", "dev");
      git(root, "add", "-A");
      git(root, "commit", "-q", "-m", "base");
      git(root, "switch", "-q", "-c", "topic");
      for (const rel of branchChanges) write(root, rel, `changed ${rel}\n`);
      for (const [from, to] of branchMoves) {
        mkdirSync(dirname(join(root, to)), { recursive: true });
        git(root, "mv", from, to);
      }
      git(root, "add", "-A");
      git(root, "commit", "-q", "-m", "change");
      for (const rel of uncommitted) write(root, rel, `new ${rel}\n`);
      for (const rel of emptyUntracked) write(root, rel, "");
    }
    // GitHub's runner sets both GITHUB_ACTIONS and CI; clear them so each
    // case tests the path it names, not the runner's (ticket 883).
    const env = { ...process.env };
    delete env.GITHUB_ACTIONS;
    delete env.CI;
    Object.assign(env, extraEnv);
    if (!(OPT_OUT in extraEnv)) delete env[OPT_OUT];

    const result = spawnSync(
      process.execPath,
      [join(root, "scripts", "run_verify.mjs")],
      { cwd: root, env, encoding: "utf8" }
    );
    return { ...result, stepRan: existsSync(join(root, "step-ran.txt")) };
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

const MARK_STEP = `node -e "require('fs').writeFileSync('step-ran.txt','')"`;
// Split so pnpm's echo of the command line is not itself a skip line.
const SKIPPING_STEP = `node -e "console.log('stub check: skip' + 'ped -- no input')"`;

describe("run_verify.mjs", () => {
  it("exits 1 naming pnpm wt:pair before any step runs when the fork is absent", () => {
    const result = runDriver({ withFork: false, step: MARK_STEP });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("pnpm wt:pair");
    expect(result.stepRan).toBe(false);
  });

  it("exits 1 when a gate skips although the fork folder is present", () => {
    const result = runDriver({ withFork: true, step: SKIPPING_STEP });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("1 gate(s)");
  });

  it("exits 1 when only a vitest test skips", () => {
    const result = runDriver({ withFork: true, steps: "test" });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("1 gate(s)");
  });

  it("exits 1 when vitest leaves no readable report, even under the opt-out", () => {
    const result = runDriver({
      withFork: true,
      steps: "test",
      env: { [OPT_OUT]: "1", FAKE_VITEST_MODE: "no-report" },
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("could not read vitest's JSON report");
  });

  it("passes a skipping gate under the opt-out", () => {
    const result = runDriver({
      withFork: true,
      step: SKIPPING_STEP,
      env: { [OPT_OUT]: "1" },
    });
    expect(result.status).toBe(0);
  });

  // The temp checkout is not a git repository, so no cache key can be
  // computed there; the driver must say so and still run every step.
  it("consults the pass cache, and runs in full when it has no key", () => {
    const result = runDriver({ withFork: true, step: MARK_STEP });
    expect(result.stdout).toContain(
      "verify: cache off -- could not compute the inputs key"
    );
    expect(result.stepRan).toBe(true);
    expect(result.status).toBe(0);
  });

  it("runs in full on CI without reading or writing the cache", () => {
    const result = runDriver({
      withFork: true,
      step: MARK_STEP,
      env: { CI: "true" },
    });
    expect(result.stdout).toContain(
      "verify: cache off -- this is CI; running in full."
    );
    expect(result.stepRan).toBe(true);
    expect(result.status).toBe(0);
  });

  it("runs a docs-only branch without the fork, and lets its fork gates skip", () => {
    const result = runDriver({
      withFork: false,
      step: SKIPPING_STEP,
      branchChanges: ["docs/a.md", ".claude/skills/x/SKILL.md"],
    });
    expect(result.stdout).toContain("changes no file that needs it");
    expect(result.status).toBe(0);
  });

  it("refuses a branch that changes code without the fork, naming the file", () => {
    const result = runDriver({
      withFork: false,
      step: MARK_STEP,
      branchChanges: ["docs/a.md", "packages/core/src/x.ts"],
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("packages/core/src/x.ts");
    expect(result.stderr).toContain("pnpm wt:pair");
    expect(result.stepRan).toBe(false);
  });

  it("counts an untracked file as part of the change", () => {
    const result = runDriver({
      withFork: false,
      step: MARK_STEP,
      branchChanges: ["docs/a.md"],
      uncommitted: ["scripts/new_gate.py"],
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("scripts/new_gate.py");
  });

  it("counts an uncommitted edit to a tracked code file as part of the change", () => {
    const result = runDriver({
      withFork: false,
      step: MARK_STEP,
      baseFiles: { "scripts/check_y.py": "print('y')\n" },
      branchChanges: ["docs/a.md"],
      uncommitted: ["scripts/check_y.py"],
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("scripts/check_y.py");
  });

  it("counts a code file renamed to Markdown as a change to the code file", () => {
    const result = runDriver({
      withFork: false,
      step: MARK_STEP,
      baseFiles: { "scripts/check_x.py": "print('a gate the fork runs')\n" },
      branchChanges: [],
      branchMoves: [["scripts/check_x.py", "docs/check_x.md"]],
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("scripts/check_x.py");
    expect(result.stepRan).toBe(false);
  });

  it("ignores empty untracked files, like the sandbox's dotfile stubs", () => {
    const result = runDriver({
      withFork: false,
      step: MARK_STEP,
      branchChanges: ["docs/a.md"],
      emptyUntracked: [".bashrc", ".mcp.json"],
    });
    expect(result.stdout).toContain("changes no file that needs it");
    expect(result.status).toBe(0);
  });

  it("names each missing setup command before any step runs", () => {
    const result = runDriver({
      withFork: true,
      step: MARK_STEP,
      omit: [
        "node_modules/.modules.yaml",
        "vendor/wowsims/db.json",
        "vendor/atlasloot/data-tbc.lua",
      ],
    });
    expect(result.status).toBe(1);
    expect(result.stderr).toContain("pnpm install --frozen-lockfile");
    expect(result.stderr).toContain("pnpm run sync:wowsims:restore");
    expect(result.stderr).toContain("pnpm run sync:atlasloot:restore");
    expect(result.stepRan).toBe(false);
  });
});

import { execFileSync } from "node:child_process";
import {
  chmodSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  readdirSync,
  rmSync,
  unlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";

import {
  FORCE_VAR,
  FORK_STEPS,
  INERT_READERS,
  checkForkStep,
  computeKeyParts,
  inertPath,
  keyOf,
  outsideKey,
  recordForkStep,
  sandboxStubs,
  verifyWithCache,
} from "./verify_cache.mjs";
import { OPT_OUT } from "./verify_fork_guard.mjs";

const TAG = "abc123";
const cleanup = [];
afterEach(() => {
  for (const dir of cleanup.splice(0)) {
    rmSync(dir, { recursive: true, force: true });
  }
});

function tempDir(prefix) {
  const dir = mkdtempSync(join(tmpdir(), prefix));
  cleanup.push(dir);
  return dir;
}

/**
 * The environment the cache sees. GIT_DIR and its kin are dropped so the
 * fixture's git acts on the temp repos, not on this checkout (ticket 742);
 * GIT_CONFIG* stays, as the pre-push hook keeps it.
 */
function baseEnv() {
  const env = {};
  for (const [name, value] of Object.entries(process.env)) {
    if (!name.startsWith("GIT_") || name.startsWith("GIT_CONFIG")) {
      env[name] = value;
    }
  }
  for (const name of [FORCE_VAR, OPT_OUT, "CI", "GITHUB_ACTIONS"]) {
    delete env[name];
  }
  return env;
}

function put(root, rel, text, mode) {
  const path = join(root, rel);
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, text);
  if (mode !== undefined) chmodSync(path, mode);
}

function git(cwd, env, ...args) {
  return execFileSync(
    "git",
    [
      "-c",
      "user.name=t",
      "-c",
      "user.email=t@t",
      "-c",
      "commit.gpgsign=false",
      ...args,
    ],
    { cwd, env, stdio: "pipe" }
  ).toString();
}

/**
 * A checkout with one file of each kind the key reads or leaves out: tracked
 * and ignored files, vendor/ inputs, install records, build outputs, and a
 * fork repo with its own generated and ignored files.
 */
function makeCheckout() {
  const root = tempDir("verify-cache-");
  const gitconfig = join(tempDir("verify-cache-gitconfig-"), "config");
  writeFileSync(gitconfig, "[core]\n\tautocrlf = false\n");
  const env = { ...baseEnv(), GIT_CONFIG_GLOBAL: gitconfig };
  // A command-scope setting, as the sandbox passes its proxy.
  env.GIT_CONFIG_PARAMETERS = [
    env.GIT_CONFIG_PARAMETERS,
    "'http.proxy=http://localhost:1'",
  ]
    .filter(Boolean)
    .join(" ");

  put(
    root,
    ".gitignore",
    [
      "node_modules/",
      "vendor/",
      "dist/",
      "dist-server/",
      "__pycache__/",
      "*.tsbuildinfo",
      ".env",
      ".scratch/*",
      ".claude/.cc-writes/",
      ".claude/scheduled_tasks.json",
      "",
    ].join("\n")
  );
  put(root, "src/a.ts", "export const a = 1;\n");
  put(root, "docs/notes.md", "# Notes\n");
  put(root, "data/wowsims.lock.json", JSON.stringify({ tag: TAG }));
  git(root, env, "init", "-q");
  git(root, env, "add", "-A");
  git(root, env, "commit", "-q", "-m", "base");

  put(root, "node_modules/.pnpm/lock.yaml", "lockfileVersion: 9\n");
  put(
    root,
    "node_modules/.modules.yaml",
    JSON.stringify({ layoutVersion: 5, prunedAt: "Thu", storeDir: "/s/a" })
  );
  put(root, "node_modules/left-pad/index.js", "x");
  put(root, "vendor/wowsims/db.json", "{}");
  put(root, "vendor/atlasloot/loot.lua", "x");
  put(root, `vendor/wowsimcli-${TAG}-linux-x64/wowsimcli`, "bin", 0o755);
  put(root, "vendor/wowsimcli-oldtag-linux-x64/wowsimcli", "old", 0o755);
  put(root, ".env", "X=1\n");
  put(root, "packages/core/dist/index.js", "built\n");
  put(root, "apps/web/dist-server/main.js", "built\n");
  put(root, "packages/core/tsconfig.tsbuildinfo", "{}");
  put(root, "scripts/__pycache__/x.pyc", "pyc");
  put(root, ".scratch/agent-runs/log.jsonl", "{}");
  put(root, ".claude/.cc-writes/a.json", "{}");
  put(root, ".claude/scheduled_tasks.json", "[]");

  const fork = join(root, "vendor", "tbc-new-fork");
  put(
    fork,
    ".gitignore",
    [
      "node_modules/",
      "dist/",
      "binary_dist/",
      "/wowsimtbc*",
      "ui/generated/",
      "",
    ].join("\n")
  );
  put(fork, "ui/tab.ts", "export const t = 1;\n");
  git(fork, env, "init", "-q");
  git(fork, env, "add", "-A");
  git(fork, env, "commit", "-q", "-m", "fork base");
  put(fork, "ui/generated/proto.ts", "gen\n");
  put(fork, "node_modules/.package-lock.json", "{}");
  put(fork, "node_modules/dep/index.js", "x");
  put(fork, "dist/tbc/lib.wasm", "wasm");
  put(fork, "binary_dist/stub", "x");
  put(fork, "wowsimtbc", "bin", 0o755);

  const c = {
    root,
    fork,
    env,
    gitconfig,
    cacheDir: tempDir("verify-cache-store-"),
    toolsText: "node v22.0.0\npnpm 12.0.0",
  };
  c.tools = async () => c.toolsText;
  return c;
}

async function keyFor(c) {
  return keyOf(
    await computeKeyParts({ root: c.root, env: c.env, tools: c.tools })
  );
}

/** Tracks a fork lock like data/wowsims-fork.lock.json's. */
function putForkLock(c, { commit = "abc", pushed = false } = {}) {
  put(
    c.root,
    "data/wowsims-fork.lock.json",
    `{\n\t"commit": "${commit}",\n\t"pushed": ${pushed},\n\t"_comment": "x"\n}\n`
  );
  git(c.root, c.env, "add", "data/wowsims-fork.lock.json");
}

const withEnv = (extra) => (c) => {
  c.env = { ...c.env, ...extra };
};

// Each change, made on its own, must move the key: a stamp for the old key
// would otherwise pass a run whose gates read something new.
const MOVES = [
  {
    what: "a tracked file's content",
    change: (c) => put(c.root, "src/a.ts", "export const a = 2;\n"),
  },
  {
    what: "a tracked file's executable bit",
    change: (c) => chmodSync(join(c.root, "src/a.ts"), 0o755),
  },
  {
    what: "the fork lock's commit",
    before: (c) => putForkLock(c),
    change: (c) => putForkLock(c, { commit: "def" }),
  },
  {
    // format:check reads the bytes, so only the flag's value is left out.
    what: "the fork lock's layout around the pushed flag",
    before: (c) => putForkLock(c),
    change: (c) =>
      put(
        c.root,
        "data/wowsims-fork.lock.json",
        '{\n\t"commit": "abc",\n\t"pushed":  false,\n\t"_comment": "x"\n}\n'
      ),
  },
  {
    what: "a tracked file deleted",
    change: (c) => unlinkSync(join(c.root, "src/a.ts")),
  },
  {
    what: "an untracked file",
    change: (c) => put(c.root, "src/new.ts", "x\n"),
  },
  {
    // format:check reads only tracked files, so tracking one matters.
    what: "an untracked file staged",
    before: (c) => put(c.root, "src/new.ts", "x\n"),
    change: (c) => git(c.root, c.env, "add", "src/new.ts"),
  },
  {
    what: "an ignored file outside the left-out folders",
    before: (c) => put(c.root, ".git/info/exclude", "/coverage.json\n"),
    change: (c) => put(c.root, "coverage.json", "{}"),
  },
  {
    // Only an empty file at a stub path is the sandbox's; content is work.
    what: "a file with content at a sandbox stub path (.mcp.json)",
    change: (c) => put(c.root, ".mcp.json", "{}\n"),
  },
  {
    what: "an empty untracked file at a path that is not a sandbox stub",
    change: (c) => put(c.root, "docs/.gitkeep", ""),
  },
  {
    what: "a new ignored folder",
    before: (c) => put(c.root, ".git/info/exclude", "/coverage/\n"),
    change: (c) => put(c.root, "coverage/index.html", "x"),
  },
  {
    what: "a build output in dist/",
    change: (c) => put(c.root, "packages/core/dist/index.js", "stale\n"),
  },
  {
    what: "a build output in dist-server/",
    change: (c) => put(c.root, "apps/web/dist-server/main.js", "stale\n"),
  },
  {
    what: "a vendor/wowsims file",
    change: (c) => put(c.root, "vendor/wowsims/db.json", "{1}"),
  },
  {
    what: "a vendor/atlasloot file",
    change: (c) => put(c.root, "vendor/atlasloot/loot.lua", "y"),
  },
  {
    what: "the wowsimcli binary for the lock's tag",
    change: (c) =>
      put(c.root, `vendor/wowsimcli-${TAG}-linux-x64/wowsimcli`, "bin2"),
  },
  {
    what: "the lock's wowsimcli tag",
    change: (c) =>
      put(c.root, "data/wowsims.lock.json", JSON.stringify({ tag: "oldtag" })),
  },
  {
    what: "the fork's HEAD commit alone",
    change: (c) =>
      git(c.fork, c.env, "commit", "-q", "--allow-empty", "-m", "empty"),
  },
  {
    what: "a tracked fork file",
    change: (c) => put(c.fork, "ui/tab.ts", "export const t = 2;\n"),
  },
  {
    what: "an untracked fork file",
    change: (c) => put(c.fork, "ui/new.ts", "x\n"),
  },
  {
    what: "a generated (ignored) fork file",
    change: (c) => put(c.fork, "ui/generated/proto.ts", "gen2\n"),
  },
  {
    what: "the fork's installed-package record",
    change: (c) => put(c.fork, "node_modules/.package-lock.json", '{"a":1}'),
  },
  {
    what: "pnpm's lock record",
    change: (c) =>
      put(c.root, "node_modules/.pnpm/lock.yaml", "lockfileVersion: 10\n"),
  },
  {
    what: "a .modules.yaml field other than prunedAt and storeDir",
    change: (c) =>
      put(
        c.root,
        "node_modules/.modules.yaml",
        JSON.stringify({ layoutVersion: 6, prunedAt: "Thu", storeDir: "/s/a" })
      ),
  },
  {
    what: "a tool version",
    change: (c) => {
      c.toolsText = "node v22.1.0\npnpm 12.0.0";
    },
  },
  {
    what: "a global git setting",
    change: (c) => writeFileSync(c.gitconfig, "[core]\n\tautocrlf = true\n"),
  },
  {
    what: "a command-scope git setting",
    change: (c) => {
      c.env = {
        ...c.env,
        GIT_CONFIG_PARAMETERS: `${c.env.GIT_CONFIG_PARAMETERS} 'core.autocrlf=true'`,
      };
    },
  },
  {
    what: "the fork's own git config",
    change: (c) => git(c.fork, c.env, "config", "core.filemode", "false"),
  },
  {
    what: "NODE_OPTIONS",
    change: withEnv({ NODE_OPTIONS: "--max-old-space-size=512" }),
  },
  { what: "a TBC_ variable", change: withEnv({ TBC_TAB_FIXTURE: "x" }) },
  { what: "a PYTHON variable", change: withEnv({ PYTHONHASHSEED: "1" }) },
  { what: "a GO variable", change: withEnv({ GOFLAGS: "-buildvcs=false" }) },
  { what: "a VITEST variable", change: withEnv({ VITEST_MAX_THREADS: "1" }) },
  { what: "TZ", change: withEnv({ TZ: "Asia/Tokyo" }) },
  { what: "an LC_ variable", change: withEnv({ LC_ALL: "C" }) },
  // mirrors:check (scripts/check_skill_mirrors.py) compares every file in
  // both skills folders, ignored files and caches included, and fails on a
  // file only one side has.
  {
    what: "a __pycache__ file in .agents/skills/",
    change: (c) => put(c.root, ".agents/skills/s/__pycache__/x.pyc", "pyc"),
  },
  {
    what: "a __pycache__ file in .claude/skills/",
    change: (c) => put(c.root, ".claude/skills/s/__pycache__/x.pyc", "pyc"),
  },
  {
    what: "an ignored editor file in .claude/skills/",
    before: (c) => put(c.root, ".git/info/exclude", "*.swp\n"),
    change: (c) => put(c.root, ".claude/skills/s/.SKILL.md.swp", "x"),
  },
];

// Inputs left out of the key on purpose (verify_cache.mjs header): a change
// to any of them alone must not cost a run.
const STAYS = [
  {
    what: "a dirty edit committed as it stood",
    before: (c) => put(c.root, "src/a.ts", "export const a = 2;\n"),
    change: (c) => git(c.root, c.env, "commit", "-q", "-am", "x"),
  },
  {
    // No code reads the flag (docs/agents/upstream-catch-up.md); landing
    // flips it on dev after the fork push, which would rerun verify.
    what: "the fork lock's pushed flag",
    before: (c) => putForkLock(c),
    change: (c) => putForkLock(c, { pushed: true }),
  },
  {
    what: "Claude Code's ignored session files under .claude/",
    change: (c) => {
      put(c.root, ".claude/.cc-writes/a.json", "{1}");
      put(c.root, ".claude/scheduled_tasks.json", "[1]");
    },
  },
  // The main folder holds these and a pair does not, so with them in the key
  // a main-folder verify could never reuse the pair's pass on the same tree.
  {
    what: "a root .env file's content: no verify step reads it",
    change: (c) => put(c.root, ".env", "X=2\n"),
  },
  {
    what: "the agent sandbox's empty stub files, untracked or ignored",
    before: (c) =>
      put(c.root, ".git/info/exclude", "/.yarnrc\n/package-lock.json\n"),
    change: (c) => {
      put(c.root, ".mcp.json", "");
      put(c.root, ".claude/loop.md", "");
      put(c.root, ".bashrc", "");
      put(c.root, ".yarnrc", "");
      put(c.root, "package-lock.json", "");
    },
  },
  {
    what: "root .env.* files",
    before: (c) => put(c.root, ".git/info/exclude", "/.env.*\n"),
    change: (c) => {
      put(c.root, ".env.local", "");
      put(c.root, ".env.test", "Y=1\n");
    },
  },
  {
    what: "files under .devflow/",
    before: (c) => put(c.root, ".git/info/exclude", ".devflow/\n"),
    change: (c) => put(c.root, ".devflow/log/run.log", "x"),
  },
  {
    what: "an ignored file under .scratch/",
    change: (c) => put(c.root, ".scratch/agent-runs/log.jsonl", "{1}"),
  },
  {
    what: "a .tsbuildinfo",
    change: (c) => put(c.root, "packages/core/tsconfig.tsbuildinfo", "{1}"),
  },
  {
    what: "a __pycache__ file",
    change: (c) => put(c.root, "scripts/__pycache__/x.pyc", "pyc2"),
  },
  {
    what: "an installed package's file",
    change: (c) => put(c.root, "node_modules/left-pad/index.js", "y"),
  },
  {
    what: ".modules.yaml's prunedAt and storeDir",
    change: (c) =>
      put(
        c.root,
        "node_modules/.modules.yaml",
        JSON.stringify({ layoutVersion: 5, prunedAt: "Fri", storeDir: "/s/b" })
      ),
  },
  {
    what: "a wowsimcli folder for another tag",
    change: (c) =>
      put(c.root, "vendor/wowsimcli-oldtag-linux-x64/wowsimcli", "o2"),
  },
  {
    what: "the fork's dist/",
    change: (c) => put(c.fork, "dist/tbc/lib.wasm", "wasm2"),
  },
  {
    what: "the fork's binary_dist/ and wowsimtbc binary",
    change: (c) => {
      put(c.fork, "binary_dist/stub", "y");
      put(c.fork, "wowsimtbc", "bin2");
    },
  },
  {
    what: "a fork dependency's file",
    change: (c) => put(c.fork, "node_modules/dep/index.js", "y"),
  },
  {
    what: "PATH",
    change: (c) => {
      c.env = { ...c.env, PATH: `/nonexistent-dir:${c.env.PATH}` };
    },
  },
  { what: FORCE_VAR, change: withEnv({ [FORCE_VAR]: "1" }) },
  {
    what: "GIT_EXEC_PATH, which git sets in hooks",
    change: (c) => {
      const execPath = execFileSync("git", ["--exec-path"]).toString().trim();
      c.env = { ...c.env, GIT_EXEC_PATH: execPath };
    },
  },
  {
    what: "pnpm's per-call variables",
    change: withEnv({
      npm_lifecycle_event: "other",
      PNPM_SCRIPT_SRC_DIR: "/x",
      INIT_CWD: "/x",
    }),
  },
  {
    what: "the sandbox's git proxy value",
    change: (c) => {
      c.env = {
        ...c.env,
        GIT_CONFIG_PARAMETERS: c.env.GIT_CONFIG_PARAMETERS.replace(
          "localhost:1",
          "localhost:2"
        ),
      };
    },
  },
];

describe("verify cache key", () => {
  it("is the same when nothing changed", async () => {
    const c = makeCheckout();
    expect(await keyFor(c)).toBe(await keyFor(c));
  });

  it.each(MOVES)("moves with $what", async ({ before, change }) => {
    const c = makeCheckout();
    if (before) before(c);
    const old = await keyFor(c);
    change(c);
    expect(await keyFor(c)).not.toBe(old);
  });

  it.each(STAYS)("stays with $what", async ({ before, change }) => {
    const c = makeCheckout();
    if (before) before(c);
    const old = await keyFor(c);
    change(c);
    expect(await keyFor(c)).toBe(old);
  });

  it.runIf(process.platform !== "win32")(
    "leaves out a device at any path, as the sandbox mounts one",
    () => {
      expect(outsideKey("/", "dev/null")).toBe(true);
      expect(outsideKey("/", "etc/hostname")).toBe(false);
    }
  );

  it.each([
    "docs/notes.md",
    "docs/adr/0001-x.md",
    "README.md",
    "PLAN.md",
    "CONTEXT.md",
    "data/wowsims-fork-layout.lock.json",
    "data/wowsims-fork-desktop.lock.json",
    "data/desktop-gate/golden-ret-p4-cap40.json",
    ".scratch/carry-forward/issues/1-x.md",
    ".scratch/stash/rank.ts",
  ])("counts %s as read by no verify step but INERT_READERS", (rel) => {
    expect(inertPath(rel)).toBe(true);
  });

  it("names only steps that verify runs as INERT_READERS", () => {
    const pkg = JSON.parse(
      readFileSync(new URL("../package.json", import.meta.url), "utf8")
    );
    const steps = pkg.scripts["verify:steps"]
      .split("&&")
      .map((s) => s.trim().replace(/^pnpm run /, ""));
    for (const step of INERT_READERS) expect(steps).toContain(step);
  });

  it.each([
    "docs/agents/known-traps.md",
    "docs/agents/home/skills/x/SKILL.md",
    "docs/fork-provenance/engine.md",
    "docs/reviews/fix-1.md",
    "docs/five-seed-spread.json",
    "AGENTS.md",
    "CLAUDE.md",
    ".claude/skills/x/SKILL.md",
    ".agents/skills/x/SKILL.md",
    "scripts/README.md",
    "data/desktop-gate/README.md",
    "data/desktop-gate/golden-ret-p4-cap40.json/x.json",
    "data/golden-ret-p4-cap40.json",
    "src/a.ts",
  ])("counts %s as read by a verify step", (rel) => {
    expect(inertPath(rel)).toBe(false);
  });

  it.each([
    ["a tracked edit", (c) => put(c.root, "docs/notes.md", "# Notes 2\n")],
    ["a new untracked file", (c) => put(c.root, "docs/new.md", "# New\n")],
    ["a deletion", (c) => unlinkSync(join(c.root, "docs/notes.md"))],
  ])("moves only the inert part with %s under docs/", async (_, change) => {
    const c = makeCheckout();
    const before = await computeKeyParts(c);
    change(c);
    const after = await computeKeyParts(c);
    const moved = Object.keys(before).filter((k) => before[k] !== after[k]);
    expect(moved).toEqual(["inert"]);
  });

  it("reads every SANDBOX_STUBS path from check_merge_ready.py", () => {
    const fromPython = execFileSync(
      "python",
      [
        "-c",
        "import check_merge_ready as m; print(chr(10).join(sorted(m.SANDBOX_STUBS)))",
      ],
      { cwd: dirname(new URL(import.meta.url).pathname), encoding: "utf8" }
    )
      .trim()
      .split("\n");
    expect([...sandboxStubs()].sort()).toEqual(fromPython);
    expect(() =>
      sandboxStubs(
        'SANDBOX_STUBS = frozenset(\n    {\n        ".a",\n        b,\n    }\n)\n'
      )
    ).toThrow(/not understood/);
  });

  it("cannot be computed in a folder that is not its own git repository", async () => {
    const c = makeCheckout();
    const sub = join(c.root, "src");
    await expect(
      computeKeyParts({ root: sub, env: c.env, tools: c.tools })
    ).rejects.toThrow();
  });

  it("cannot be computed when the lock's tag would nest a folder", async () => {
    const c = makeCheckout();
    put(c.root, "data/wowsims.lock.json", JSON.stringify({ tag: "feature/x" }));
    await expect(keyFor(c)).rejects.toThrow(/tag/);
  });
});

/** Runs verifyWithCache with stand-ins for the full and the inert run. */
async function verify(c, { env = c.env, full, inert } = {}) {
  const lines = [];
  let ran = false;
  let ranInert = false;
  const code = await verifyWithCache({
    root: c.root,
    env,
    cacheDir: c.cacheDir,
    tools: c.tools,
    log: (line) => lines.push(line),
    runFull: async () => {
      ran = true;
      return full ? full(c) : { code: 0, ran: 7, skipped: 0 };
    },
    runInert: async () => {
      ranInert = true;
      return inert ? inert(c) : { code: 0 };
    },
  });
  return { code, lines, ran, ranInert, text: lines.join("\n") };
}

const stamps = (c) =>
  readdirSync(c.cacheDir).filter((f) => f.endsWith(".json"));

describe("verifyWithCache", () => {
  it("runs in full and leaves a stamp; the same inputs then pass without a run", async () => {
    const c = makeCheckout();
    const first = await verify(c);
    expect(first).toMatchObject({ code: 0, ran: true });
    expect(stamps(c)).toHaveLength(1);

    const second = await verify(c);
    expect(second).toMatchObject({ code: 0, ran: false });
    expect(second.lines.some((l) => l.startsWith("verify: cached -- "))).toBe(
      true
    );
  });

  it("keeps the cached line free of `gates:`, so log counts of real runs stay honest", async () => {
    const c = makeCheckout();
    await verify(c);
    const hit = await verify(c);
    expect(hit.ran).toBe(false);
    expect(hit.text).not.toMatch(/gates:/);
  });

  it.each([
    ["a tracked edit", (c) => put(c.root, "src/a.ts", "export const a = 3;\n")],
    ["a fork edit", (c) => put(c.fork, "ui/tab.ts", "export const t = 3;\n")],
    ["a changed NODE_OPTIONS", withEnv({ NODE_OPTIONS: "--no-warnings" })],
  ])("runs in full after %s", async (_, change) => {
    const c = makeCheckout();
    await verify(c);
    change(c);
    expect((await verify(c)).ran).toBe(true);
  });

  it("names the parts that changed since this folder's last stamp", async () => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "src/a.ts", "export const a = 3;\n");
    withEnv({ NODE_OPTIONS: "--no-warnings" })(c);
    const miss = await verify(c);
    expect(miss.ran).toBe(true);
    expect(miss.text).toMatch(/main-tree/);
    expect(miss.text).toMatch(/env/);
  });

  // A green run that leaves no stamp (here an input moved while it ran) is
  // still a pass, so the next miss must not call the older stamp "the last
  // pass": NODE_OPTIONS did not change since the run that just passed.
  it("compares with the last stamp, and says so, when a later pass left none", async () => {
    const c = makeCheckout();
    await verify(c);
    withEnv({ NODE_OPTIONS: "--no-warnings" })(c);
    const unstamped = await verify(c, {
      full: (cc) => {
        put(cc.root, "src/a.ts", "export const a = 5;\n");
        return { code: 0, ran: 7, skipped: 0 };
      },
    });
    expect(unstamped.code).toBe(0);
    expect(stamps(c)).toHaveLength(1);
    const miss = await verify(c, {
      full: () => ({ code: 1, ran: 0, skipped: 0 }),
    });
    expect(miss.text).toMatch(/env/);
    expect(miss.text).not.toMatch(/since the last pass here/);
    expect(miss.text).toMatch(/since the last pass stamped here: /);
  });

  it(`runs in full under ${FORCE_VAR}=1 and still leaves a stamp`, async () => {
    const c = makeCheckout();
    await verify(c);
    const forced = await verify(c, { env: { ...c.env, [FORCE_VAR]: "1" } });
    expect(forced.ran).toBe(true);
    rmSync(c.cacheDir, { recursive: true, force: true });
    await verify(c, { env: { ...c.env, [FORCE_VAR]: "1" } });
    expect(stamps(c)).toHaveLength(1);
    expect((await verify(c)).ran).toBe(false);
  });

  it("leaves no stamp after a failed run", async () => {
    const c = makeCheckout();
    const failed = await verify(c, {
      full: () => ({ code: 1, ran: 0, skipped: 0 }),
    });
    expect(failed.code).toBe(1);
    expect(stamps(c)).toHaveLength(0);
    expect((await verify(c)).ran).toBe(true);
  });

  it("leaves no stamp after a run that reported skips", async () => {
    const c = makeCheckout();
    await verify(c, { full: () => ({ code: 0, ran: 5, skipped: 2 }) });
    expect(stamps(c)).toHaveLength(0);
  });

  it.each([
    ["the opt-out", { [OPT_OUT]: "1" }],
    ["GitHub Actions", { GITHUB_ACTIONS: "true" }],
    ["CI", { CI: "true" }],
    ["GIT_DIR", { GIT_DIR: "/elsewhere/.git" }],
    ["GIT_INDEX_FILE", { GIT_INDEX_FILE: "/elsewhere/index" }],
  ])("neither reads nor leaves a stamp under %s", async (_, extra) => {
    const c = makeCheckout();
    const env = { ...c.env, ...extra };
    const off = await verify(c, { env });
    expect(off.ran).toBe(true);
    expect(stamps(c)).toHaveLength(0);

    await verify(c);
    expect(stamps(c)).toHaveLength(1);
    expect((await verify(c, { env })).ran).toBe(true);
  });

  it("leaves no stamp when a key input changed while verify ran", async () => {
    const c = makeCheckout();
    const run = await verify(c, {
      full: (cc) => {
        put(cc.root, "src/a.ts", "export const a = 4;\n");
        return { code: 0, ran: 7, skipped: 0 };
      },
    });
    expect(stamps(c)).toHaveLength(0);
    expect(run.text).toMatch(/main-tree/);
  });

  it("leaves a stamp for the rebuilt outputs when verify's own build rewrote them", async () => {
    const c = makeCheckout();
    await verify(c, {
      full: (cc) => {
        put(cc.root, "packages/core/dist/index.js", "rebuilt\n");
        return { code: 0, ran: 7, skipped: 0 };
      },
    });
    expect(stamps(c)).toHaveLength(1);
    expect((await verify(c)).ran).toBe(false);
  });

  // The stamp is a saving, not part of the verdict: a cache folder that
  // cannot be written (read-only home, a full disk, or two sandboxed runs
  // whose fresh PID namespaces give the same temp name) must not turn a
  // green run red.
  it("keeps a green run green when the stamp cannot be written", async () => {
    const c = makeCheckout();
    const blocker = join(tempDir("verify-cache-blocker-"), "file");
    writeFileSync(blocker, "");
    c.cacheDir = join(blocker, "store");
    const run = await verify(c);
    expect(run.ran).toBe(true);
    expect(run.code).toBe(0);
    expect(run.text).toMatch(/verify: no pass stamp -- /);
  });

  // The key reads keyed variables such as DATABASE_URL, and once read .env;
  // only digests may leave the process (owner's rule: leave secrets unread).
  it("never prints or stores the bytes of .env or a keyed variable's value", async () => {
    const marker = "s3cr3t-876-marker";
    const c = makeCheckout();
    put(c.root, ".env", `WCL_CLIENT_SECRET=${marker}\n`);
    withEnv({ DATABASE_URL: `postgres://u:${marker}@h/db` })(c);
    const runs = [await verify(c), await verify(c)];
    put(c.root, ".env", `WCL_CLIENT_SECRET=${marker}-2\n`);
    withEnv({ DATABASE_URL: `postgres://u:${marker}-2@h/db` })(c);
    runs.push(await verify(c));
    runs.push(await verify(c, { env: { ...c.env, [FORCE_VAR]: "1" } }));
    for (const run of runs) expect(run.text).not.toContain(marker);
    for (const name of readdirSync(c.cacheDir)) {
      expect(readFileSync(join(c.cacheDir, name), "utf8")).not.toContain(
        marker
      );
    }
    expect(runs.map((r) => r.ran)).toEqual([true, false, true, true]);
  });

  it("runs only format:check and desktop-gate:unit:check when nothing but inert paths changed since a pass, and stamps it", async () => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "docs/notes.md", "# Notes 2\n");
    put(c.root, ".scratch/carry-forward/issues/2-y.md", "Status: open\n");
    put(c.root, "data/desktop-gate/golden-ret-p2-c40.json", "{}\n");
    const run = await verify(c);
    expect(run).toMatchObject({ code: 0, ran: false, ranInert: true });
    expect(run.text).toContain(
      "running format:check, desktop-gate:unit:check only."
    );
    expect(stamps(c)).toHaveLength(2);
    const again = await verify(c);
    expect(again).toMatchObject({ ran: false, ranInert: false });
    expect(again.text).toMatch(/^verify: cached -- /m);
    expect(again.text).toContain(
      "passed format:check, desktop-gate:unit:check at "
    );
    expect(again.text).toMatch(/ and the rest in full at /);
  });

  it.each([
    ["a tracked source file", (c) => put(c.root, "src/a.ts", "x\n")],
    ["a file under docs/agents/", (c) => put(c.root, "docs/agents/a.md", "x")],
    ["a fork file", (c) => put(c.fork, "ui/tab.ts", "x\n")],
  ])("runs in full when an inert edit comes with %s", async (_, change) => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "docs/notes.md", "# Notes 2\n");
    change(c);
    const run = await verify(c);
    expect(run).toMatchObject({ ran: true, ranInert: false });
  });

  it("returns format:check's failure after an inert-only change and leaves no stamp", async () => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "docs/notes.md", "#   Notes\n");
    const run = await verify(c, { inert: () => ({ code: 1 }) });
    expect(run).toMatchObject({ code: 1, ran: false, ranInert: true });
    expect(stamps(c)).toHaveLength(1);
  });

  it(`runs in full after an inert-only change under ${FORCE_VAR}=1`, async () => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "docs/notes.md", "# Notes 2\n");
    const run = await verify(c, { env: { ...c.env, [FORCE_VAR]: "1" } });
    expect(run).toMatchObject({ ran: true, ranInert: false });
  });

  it("leaves no stamp when a non-inert input changed while format:check ran", async () => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "docs/notes.md", "# Notes 2\n");
    const run = await verify(c, {
      inert: (cc) => {
        put(cc.root, "src/a.ts", "export const a = 9;\n");
        return { code: 0 };
      },
    });
    expect(run).toMatchObject({ code: 0, ranInert: true });
    expect(stamps(c)).toHaveLength(1);
    expect(run.text).toMatch(/main-tree/);
  });

  it("leaves no stamp when a build output changed while format:check ran", async () => {
    const c = makeCheckout();
    await verify(c);
    put(c.root, "docs/notes.md", "# Notes 2\n");
    const run = await verify(c, {
      inert: (cc) => {
        put(cc.root, "packages/core/dist/index.js", "stale\n");
        return { code: 0 };
      },
    });
    expect(run).toMatchObject({ code: 0, ranInert: true });
    expect(stamps(c)).toHaveLength(1);
    expect(run.text).toMatch(/build-outputs/);
  });

  it("runs in full when the stamp will not parse", async () => {
    const c = makeCheckout();
    await verify(c);
    const [name] = stamps(c);
    writeFileSync(join(c.cacheDir, name), "{not json");
    const run = await verify(c);
    expect(run.ran).toBe(true);
    expect(run.text).toMatch(/could not be read/);
  });

  it.each([
    [
      "a missing install record",
      (c) => unlinkSync(join(c.fork, "node_modules", ".package-lock.json")),
    ],
    [
      "a tool that will not report its version",
      (c) => {
        c.tools = async () => {
          throw new Error("go: not found");
        };
      },
    ],
  ])("runs in full and leaves no stamp with %s", async (_, breakIt) => {
    const c = makeCheckout();
    breakIt(c);
    const run = await verify(c);
    expect(run.ran).toBe(true);
    expect(run.text).toMatch(/verify: cache off -- /);
    expect(stamps(c)).toHaveLength(0);
  });
});

/** Pins the fork lock to the fork's HEAD and adds the gates' own scripts. */
function pinFork(c, { branchedFrom = "base0" } = {}) {
  const head = git(c.fork, c.env, "rev-parse", "HEAD").trim();
  put(
    c.root,
    "data/wowsims-fork.lock.json",
    `{\n\t"commit": "${head}",\n\t"branchedFrom": "${branchedFrom}",\n\t"pushed": false\n}\n`
  );
  if (!existsSync(join(c.root, "package.json"))) {
    put(c.root, "package.json", stepCommands("check"));
  }
  for (const name of [
    "check_fork_tests.py",
    "check_fork_lint.py",
    "_fork_gate.py",
  ]) {
    if (!existsSync(join(c.root, "scripts", name))) {
      put(c.root, `scripts/${name}`, `# ${name}\n`);
    }
  }
}

/** A package.json whose fork steps run `python scripts/<step>.py --<flag>`. */
const stepCommands = (flag) =>
  JSON.stringify({
    scripts: {
      "fork-lint:check": `python scripts/check_fork_lint.py --${flag}`,
      "fork-tests:check": `python scripts/check_fork_tests.py --${flag}`,
    },
  });

/** Commits the fork's working tree and pins the lock to the new HEAD. */
function commitFork(c, ...flags) {
  git(c.fork, c.env, "commit", "-q", "-a", ...flags, "-m", "fork step");
  pinFork(c);
}

async function stepCheck(c, step, env = c.env) {
  return checkForkStep({
    root: c.root,
    env,
    step,
    cacheDir: c.cacheDir,
    tools: c.tools,
  });
}

/** Leaves the stamp a green run of `step` leaves. */
async function stepPass(c, step, { env = c.env, during } = {}) {
  const found = await stepCheck(c, step, env);
  if (during) during(c);
  await recordForkStep({
    root: c.root,
    env,
    step,
    key: found.key,
    cacheDir: c.cacheDir,
    tools: c.tools,
  });
  return found;
}

describe("fork step stamps", () => {
  it.each(FORK_STEPS)(
    "%s passes from its stamp, and a main-repo edit keeps the stamp",
    async (step) => {
      const c = makeCheckout();
      pinFork(c);
      expect((await stepCheck(c, step)).hit).toBeNull();
      await stepPass(c, step);
      put(c.root, "src/a.ts", "export const a = 7;\n");
      expect((await stepCheck(c, step)).hit).not.toBeNull();
    }
  );

  it("passes a re-pin to a fork commit whose tree already passed", async () => {
    const c = makeCheckout();
    pinFork(c);
    for (const step of FORK_STEPS) await stepPass(c, step);
    commitFork(c, "--allow-empty");
    for (const step of FORK_STEPS) {
      expect((await stepCheck(c, step)).hit).not.toBeNull();
    }
  });

  it("does not pass when the fork's HEAD is not the lock's commit", async () => {
    const c = makeCheckout();
    pinFork(c);
    for (const step of FORK_STEPS) await stepPass(c, step);
    git(c.fork, c.env, "commit", "-q", "--allow-empty", "-m", "unpinned");
    for (const step of FORK_STEPS) {
      expect(await stepCheck(c, step)).toMatchObject({ hit: null, key: null });
    }
  });

  // Each change alone must miss: the step reads it.
  it.each([
    ["a fork tracked file", (c) => put(c.fork, "ui/tab.ts", "x\n")],
    ["a fork untracked file", (c) => put(c.fork, "ui/new.test.ts", "x\n")],
    ["a fork generated file", (c) => put(c.fork, "ui/generated/proto.ts", "2")],
    [
      "the fork's install record",
      (c) => put(c.fork, "node_modules/.package-lock.json", '{"a":1}'),
    ],
    [
      "the gate's script",
      (c) => put(c.root, "scripts/_fork_gate.py", "# changed\n"),
    ],
    [
      "the step's command in package.json",
      (c) => put(c.root, "package.json", stepCommands("changed")),
    ],
    ["a tool version", (c) => (c.toolsText += "\nnode v22.1.0")],
    ["NODE_OPTIONS", withEnv({ NODE_OPTIONS: "--no-warnings" })],
  ])("misses after %s", async (_, change) => {
    const c = makeCheckout();
    pinFork(c);
    for (const step of FORK_STEPS) await stepPass(c, step);
    change(c);
    for (const step of FORK_STEPS) {
      expect((await stepCheck(c, step)).hit).toBeNull();
    }
  });

  it("misses fork-lint only after branchedFrom moves, which only it reads", async () => {
    const c = makeCheckout();
    pinFork(c);
    for (const step of FORK_STEPS) await stepPass(c, step);
    pinFork(c, { branchedFrom: "base1" });
    expect((await stepCheck(c, "fork-lint:check")).hit).toBeNull();
    expect((await stepCheck(c, "fork-tests:check")).hit).not.toBeNull();
  });

  // fork-lint lists files with `git diff branchedFrom HEAD`, which reads
  // HEAD's tree, not the working tree.
  it("misses fork-lint when HEAD's tree differs under the same working tree", async () => {
    const c = makeCheckout();
    put(c.fork, "ui/tab.ts", "export const t = 2;\n");
    pinFork(c);
    await stepPass(c, "fork-lint:check");
    commitFork(c);
    expect((await stepCheck(c, "fork-lint:check")).hit).toBeNull();
  });

  it("keeps one step's stamp from passing the other", async () => {
    const c = makeCheckout();
    pinFork(c);
    await stepPass(c, "fork-tests:check");
    expect((await stepCheck(c, "fork-lint:check")).hit).toBeNull();
  });

  it("leaves no stamp when an input moved while the step ran", async () => {
    const c = makeCheckout();
    pinFork(c);
    await stepPass(c, "fork-tests:check", {
      during: (cc) => put(cc.fork, "ui/tab.ts", "export const t = 5;\n"),
    });
    put(c.fork, "ui/tab.ts", "export const t = 1;\n");
    expect((await stepCheck(c, "fork-tests:check")).hit).toBeNull();
  });

  it(`does not read a stamp under ${FORCE_VAR}=1 but leaves one`, async () => {
    const c = makeCheckout();
    pinFork(c);
    const forced = { ...c.env, [FORCE_VAR]: "1" };
    await stepPass(c, "fork-tests:check");
    expect((await stepCheck(c, "fork-tests:check", forced)).hit).toBeNull();
    rmSync(c.cacheDir, { recursive: true, force: true });
    await stepPass(c, "fork-tests:check", { env: forced });
    expect((await stepCheck(c, "fork-tests:check")).hit).not.toBeNull();
  });

  it.each([
    ["the opt-out", { [OPT_OUT]: "1" }],
    ["CI", { CI: "true" }],
  ])("neither reads nor leaves a stamp under %s", async (_, extra) => {
    const c = makeCheckout();
    pinFork(c);
    const env = { ...c.env, ...extra };
    await stepPass(c, "fork-tests:check", { env });
    expect((await stepCheck(c, "fork-tests:check")).hit).toBeNull();
    await stepPass(c, "fork-tests:check");
    expect(await stepCheck(c, "fork-tests:check", env)).toMatchObject({
      hit: null,
      key: null,
    });
  });

  it("leaves the full-run stamps alone", async () => {
    const c = makeCheckout();
    pinFork(c);
    await stepPass(c, "fork-tests:check");
    expect(stamps(c)).toHaveLength(0);
  });
});

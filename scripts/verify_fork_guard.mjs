/**
 * Refuses `pnpm verify` in a local checkout that is not set up, that has no
 * fork clone while its branch changes something the fork gates check, or
 * whose gates skip.
 *
 * Each fork gate skips with exit 0 when `vendor/tbc-new-fork` is absent
 * (`vendor/` is gitignored), and `.github/workflows/verify.yml` never
 * restores the fork, so CI needs that skip. Locally the same skip let a
 * plain worktree report green while it checked none of the tab's code.
 * A fork folder that `pnpm wt:pair` did not finish building (no `make proto`
 * output, no `node_modules`) passes the folder test but still skips the
 * fork suites, so a local run also fails when any gate skipped.
 *
 * A branch that changes only files no fork gate reads loses nothing when
 * those gates skip, so it may run without the fork (ticket 801): most
 * branches now live in fork-less T3 worktrees, and the main folder stays on
 * dev. `needsFork` is that list.
 *
 * Without `pnpm install` or the two vendor restores, the steps fail with
 * errors that name neither (ticket 801: a missing `node_modules` showed up
 * as lint-staged's "prettier ENOENT", missing vendor files as about 30
 * vitest `loadJson` failures), so `setupGuard` names the command first.
 *
 * CI is recognized by GITHUB_ACTIONS, which GitHub sets to "true". GitHub's
 * "Default environment variables" table
 * (https://docs.github.com/en/actions/reference/workflows-and-actions/variables#default-environment-variables)
 * says "You can't overwrite the value of the default environment variables
 * named `GITHUB_*`" but "Currently you can overwrite the value of the `CI`
 * variable", and some local tools set CI to turn off prompts (hypothesis,
 * untested), so CI alone would switch the guard off on a laptop.
 */

export const OPT_OUT = "TBC_VERIFY_WITHOUT_FORK";

const PAIR_HINT =
  "  As a worker, stop and report this to whoever sent you. Otherwise move the work to a pair: commit it, run `git switch --detach` here (a branch checked out in another folder cannot be used), then `pnpm wt:pair <name> <branch> --fork-detached` (docs/agents/paired-worktrees.md § Make one).";

const OPT_OUT_HINT = `  ${OPT_OUT}=1 switches off these fork checks, not the setup check; use it only when you can say why the fork gates do not apply (bash or Git Bash: \`${OPT_OUT}=1 pnpm verify\`; PowerShell: \`$env:${OPT_OUT}='1'; pnpm verify\`). \`git push\` and \`pnpm merge-to-dev\` run verify too.`;

/** The vendored inputs every checkout needs, and what restores each. */
export const RESTORES = [
  {
    dir: "vendor/wowsims",
    lock: "data/wowsims.lock.json",
    command: "pnpm run sync:wowsims:restore",
  },
  {
    dir: "vendor/atlasloot",
    lock: "data/atlasloot.lock.json",
    command: "pnpm run sync:atlasloot:restore",
  },
];

/** @param {Record<string, string | undefined>} env */
export function isExempt(env) {
  return env.GITHUB_ACTIONS === "true" || env[OPT_OUT] === "1";
}

/**
 * Whether a fork gate could catch a problem in this repo path.
 *
 * The fork gates read the fork, the code and data under test, and two
 * Markdown records: `check_engine_port_drift.py` reads
 * docs/fork-provenance/engine.md and `sync_fork_universes.py` reads
 * docs/fork-provenance/data.md. Every other `.md` path that a fork-reading
 * script or suite names is in a comment (grep of scripts/ and
 * packages/core/test/ on 2026-11-29). Anything not listed as fork-free
 * counts as needing the fork, so a new kind of file fails closed.
 *
 * @param {string} path repo-relative, forward slashes
 */
export function needsFork(path) {
  if (path.startsWith("docs/fork-provenance/")) return true;
  if (/^\.(claude|agents|scratch)\//.test(path)) return false;
  return !path.endsWith(".md");
}

/**
 * @param {string[] | null | undefined} paths the branch's changed paths
 * @returns {boolean} true only for a known, non-empty change of fork-free files
 */
export function forkFreeChange(paths) {
  return Array.isArray(paths) && paths.length > 0 && !paths.some(needsFork);
}

/**
 * @param {{
 *   forkPresent: boolean,
 *   env: Record<string, string | undefined>,
 *   changedPaths?: string[] | null,
 *   changeError?: string,
 * }} input `changedPaths` is the branch's change against dev; null or
 *   absent means it could not be listed, and `changeError` says why.
 * @returns {string | null} the refusal to print, or null when verify may run
 */
export function forkGuard({ forkPresent, env, changedPaths, changeError }) {
  if (forkPresent || isExempt(env) || forkFreeChange(changedPaths)) {
    return null;
  }
  let why;
  if (!Array.isArray(changedPaths)) {
    why = `verify could not list this branch's change against dev${changeError ? ` (${changeError})` : ""}, so it cannot tell whether the fork gates apply.`;
  } else if (changedPaths.length === 0) {
    why =
      "this branch has no change against dev, so there is nothing that verify could clear without the fork.";
  } else {
    why = `this branch changes files the fork gates check:\n${changedPaths
      .filter(needsFork)
      .map((p) => `    ${p}`)
      .join("\n")}`;
  }
  return [
    `verify: refused -- vendor/tbc-new-fork is absent, and ${why}`,
    "  Only Markdown outside docs/fork-provenance/, and files under .claude/, .agents/ or .scratch/, can be verified without the fork.",
    PAIR_HINT,
    OPT_OUT_HINT,
  ].join("\n");
}

/**
 * @param {{nodeModules: boolean, missingVendor: string[]}} input
 *   `missingVendor`: repo paths under a RESTORES dir that its lock names but
 *   the checkout lacks
 * @returns {string | null} the refusal to print, or null when set up
 */
export function setupGuard({ nodeModules, missingVendor }) {
  const lines = [];
  if (!nodeModules) {
    lines.push(
      "  node_modules is missing: run `pnpm install --frozen-lockfile`."
    );
  }
  for (const { dir, command } of RESTORES) {
    const missing = missingVendor.filter((p) => p.startsWith(`${dir}/`));
    if (missing.length === 0) continue;
    const shown = missing.slice(0, 3).join(", ");
    const more = missing.length > 3 ? ` and ${missing.length - 3} more` : "";
    lines.push(`  ${shown}${more} missing: run \`${command}\`.`);
  }
  if (lines.length === 0) return null;
  return [
    "verify: refused -- this checkout is not set up, so its steps would fail with errors that do not say why. Run these here, then verify again:",
    ...lines,
  ].join("\n");
}

/**
 * A half-built fork skips only vitest suites
 * (packages/core/test/fork-engine-harness.ts), so the vitest count is its
 * own argument and has its own test.
 *
 * @param {{
 *   pythonSkipCount: number,
 *   vitestSkipCount: number,
 *   env: Record<string, string | undefined>,
 *   withoutFork?: boolean,
 * }} input `withoutFork`: forkGuard let this run go ahead with no fork
 *   because its change is fork-free, so the fork gates are meant to skip
 * @returns {string | null} the failure to print, or null when the run passes
 */
export function skipGuard({
  pythonSkipCount,
  vitestSkipCount,
  env,
  withoutFork = false,
}) {
  const skipped = pythonSkipCount + vitestSkipCount;
  if (skipped === 0 || withoutFork || isExempt(env)) {
    return null;
  }
  return [
    `verify: failed -- ${skipped} gate(s) or test(s) skipped (reasons above). Outside CI every gate must run; a skip means a missing vendor/ input, such as a fork that \`pnpm wt:pair\` did not finish building.`,
    "  Restore what the skip reasons name and run verify again until it reports no skips; in a pair whose build did not finish, run `pnpm wt:unpair <name>` and make it again.",
    OPT_OUT_HINT,
  ].join("\n");
}

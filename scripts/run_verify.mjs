#!/usr/bin/env node
/**
 * Runs `pnpm verify`'s step chain and prints a tail summary counting how many
 * gates actually ran versus skipped (ticket 400).
 *
 * The problem: CI never restores `vendor/tbc-new-fork` (gitignored), so seven
 * of verify's python steps and several vitest test files skip cleanly (exit 0
 * / a "skipped" assertion) when it's absent. A CI run that tested none of the
 * ported engine emitted the same green tick as a full local run — nothing
 * counted the difference. This script is that count. Outside CI, an absent
 * fork is refused before any step runs unless the branch changes only files
 * no fork gate reads, and any skip fails a run that needed the fork
 * (verify_fork_guard.mjs). A checkout missing `pnpm install` or a vendor
 * restore is refused first, naming the command.
 *
 * Deliberately step-generic: it reads the step list out of package.json's own
 * `verify` script rather than hardcoding which steps are fork-gated, and
 * detects a skip by the "<name>: skipped -- <reason>" line each fork-gated
 * python script already prints (verified against every one of the seven by
 * hand — see the handoff for this ticket). A step gaining or losing a fork
 * guard needs no edit here.
 *
 * `preflight:node` is excluded from the step list: it is a version guard, not
 * a gate, and this script already requires Node to run at all.
 *
 * Before the first step, verify_cache.mjs looks for a stamp left by a green
 * full run of these exact inputs, and after a green run leaves one (ticket
 * 876). When only files no other step reads changed since a stamp, it runs
 * just the steps that read them. fork-tests:check and fork-lint:check keep a
 * stamp each, keyed by the fork's files, so a run whose fork files already
 * passed skips them. TBC_VERIFY_FRESH=1 runs every step regardless.
 */

import { spawn, spawnSync } from "node:child_process";
import {
  existsSync,
  lstatSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  statSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  checkForkStep,
  FORCE_VAR,
  FORK_STEPS,
  INERT_READERS,
  recordForkStep,
  verifyWithCache,
} from "./verify_cache.mjs";
import {
  forkFreeChange,
  forkGuard,
  isExempt,
  RESTORES,
  setupGuard,
  skipGuard,
} from "./verify_fork_guard.mjs";
import {
  extractPythonSkips,
  extractVitestSkips,
  formatSeconds,
  formatSummary,
  formatVitestFailures,
} from "./verify_summary.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const pkg = JSON.parse(readFileSync(join(ROOT, "package.json"), "utf8"));

/**
 * @returns {string[]} `pnpm run <script>` names, in order, from package.json's
 *   `verify:steps` chain.
 *
 * `verify` itself is `preflight:node && pointers:check && node
 * scripts/run_verify.mjs`. The preflight check runs outside this script,
 * before Node's own version could be the reason a step fails oddly; the
 * pointer check runs outside it so the verify cache never skips it, since
 * it reads files under ~/.claude that no cache key covers. The real step
 * list lives in `verify:steps` so both `pnpm run verify:steps` (the old
 * plain chain, kept as an escape hatch) and this driver read one definition.
 */
function verifySteps() {
  return pkg.scripts["verify:steps"]
    .split("&&")
    .map((s) => s.trim())
    .filter((s) => s.length > 0)
    .map((s) => {
      const m = s.match(/^pnpm run (\S+)$/);
      if (!m) {
        throw new Error(`run_verify.mjs: could not parse verify step "${s}"`);
      }
      return m[1];
    });
}

/**
 * Runs a command and captures its combined stdout+stderr.
 *
 * Always goes around `pnpm run <script> -- <args>`: on this pnpm/Windows
 * combination that form forwards the literal `--` into the child's own argv
 * instead of stripping it (broke both `layout-gate:check --preview-skip` and
 * `vitest run --reporter=json`, the latter silently -- vitest fell back to
 * its default reporter and left no file for extractVitestSkips to read,
 * which was caught only by grepping a full verify log for "ENOENT", not by
 * any exit code). Callers pass the underlying binary directly instead of a
 * `pnpm run` script name.
 *
 * @param {string} command
 * @param {string[]} args
 * @param {{stream?: boolean}} [options] `stream: true` echoes output live, for
 *   the steps a human watches a `pnpm verify` run for progress.
 * @returns {Promise<{code: number, output: string}>}
 */
function run(command, args, { stream = false } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd: ROOT,
      stdio: ["ignore", "pipe", "pipe"],
      // Windows resolves a bare `pnpm` only through a shell -- spawn()
      // without shell:true throws EINVAL there instead of ENOENT, which is
      // easy to misread as a broken script rather than a platform quirk.
      shell: process.platform === "win32" && command === "pnpm",
    });
    let output = "";
    child.stdout.on("data", (d) => {
      output += d.toString();
      if (stream) process.stdout.write(d);
    });
    child.stderr.on("data", (d) => {
      output += d.toString();
      if (stream) process.stderr.write(d);
    });
    child.on("error", reject);
    child.on("close", (code) => resolve({ code: code ?? 1, output }));
  });
}

async function main() {
  const setupRefusal = setupGuard(setupState());

  // Same test as the gates' `FORK_ROOT.is_dir()` (scripts/_fork_gate.py).
  const forkPresent =
    statSync(join(ROOT, "vendor", "tbc-new-fork"), {
      throwIfNoEntry: false,
    })?.isDirectory() === true;
  // Listed only when it decides something: no fork, and no CI or opt-out.
  const change =
    forkPresent || isExempt(process.env) ? { paths: null } : branchChange();
  const forkRefusal = forkGuard({
    forkPresent,
    env: process.env,
    changedPaths: change.paths,
    changeError: change.error,
  });

  const refusals = [setupRefusal, forkRefusal].filter(Boolean);
  if (refusals.length > 0) {
    console.error(refusals.join("\n\n"));
    process.exitCode = 1;
    return;
  }

  const withoutFork =
    !forkPresent && !isExempt(process.env) && forkFreeChange(change.paths);
  if (withoutFork) {
    console.log(
      `verify: vendor/tbc-new-fork is absent, and this branch changes no file that needs it (${change.paths.length} changed, all Markdown outside docs/fork-provenance/ or under .claude/, .agents/, .scratch/); the fork gates may skip.`
    );
  }

  process.exitCode = await verifyWithCache({
    root: ROOT,
    env: process.env,
    runFull: () => runSteps({ withoutFork }),
    runInert,
  });
}

/** Runs the steps that read the files only they read. */
async function runInert() {
  for (const step of INERT_READERS) {
    const start = performance.now();
    const { code } = await run("pnpm", ["run", step], { stream: true });
    const seconds = formatSeconds(performance.now() - start);
    console.log(
      `verify: ${step} ${code === 0 ? "passed" : "failed"} (${seconds})`
    );
    if (code !== 0) return { code };
  }
  return { code: 0 };
}

/**
 * What `pnpm install` and the vendor restores leave behind.
 *
 * @returns {{nodeModules: boolean, missingVendor: string[]}}
 */
function setupState() {
  const missingVendor = [];
  for (const { dir, lock } of RESTORES) {
    const files = JSON.parse(readFileSync(join(ROOT, lock), "utf8")).files;
    for (const name of Object.keys(files)) {
      if (!existsSync(join(ROOT, dir, name)))
        missingVendor.push(`${dir}/${name}`);
    }
  }
  return {
    // pnpm writes this last, so a half-finished install lacks it.
    nodeModules: existsSync(join(ROOT, "node_modules", ".modules.yaml")),
    missingVendor,
  };
}

/**
 * The paths this checkout changes against the local dev branch: commits
 * since the merge base, uncommitted edits, and untracked files.
 *
 * Untracked files that are not regular or are empty are left out: the agent
 * sandbox drops character devices and empty files into the checkout
 * (`.bashrc`, `.mcp.json`; scripts/check_merge_ready.py SANDBOX_STUBS), and
 * they hold no work.
 *
 * @returns {{paths: string[] | null, error?: string}} null paths on any git
 *   failure, which forkGuard treats as needing the fork
 */
function branchChange() {
  const git = (...args) => {
    const r = spawnSync("git", args, { cwd: ROOT, encoding: "utf8" });
    if (r.error) throw r.error;
    if (r.status !== 0) {
      throw new Error(`git ${args.join(" ")}: ${r.stderr.trim()}`);
    }
    return r.stdout;
  };
  const split = (out) => out.split("\0").filter((p) => p.length > 0);
  try {
    const base = git("merge-base", "HEAD", "refs/heads/dev").trim();
    const changed = split(
      git("diff", "--name-only", "--no-renames", "-z", base)
    );
    const untracked = split(
      git("ls-files", "--others", "--exclude-standard", "-z")
    ).filter((p) => {
      const st = lstatSync(join(ROOT, p), { throwIfNoEntry: false });
      return st?.isFile() === true && st.size > 0;
    });
    return { paths: [...new Set([...changed, ...untracked])] };
  } catch (err) {
    return { paths: null, error: String(err.message ?? err) };
  }
}

/**
 * Runs every step and prints the summary.
 *
 * @param {{withoutFork: boolean}} opts `withoutFork`: the fork is absent
 *   and the change needs none, so fork-gate skips do not fail the run
 * @returns {Promise<{code: number, ran: number, skipped: number}>} the exit
 *   code, and the gate counts the summary line printed (0 when a step failed)
 */
async function runSteps({ withoutFork }) {
  const steps = verifySteps();
  const startedAt = performance.now();
  const stepTimes = [];
  const pythonSkips = [];
  let stepsRan = 0;
  let vitestSkips = { ran: 0, skipped: 0, reasons: [] };

  const tmpDir = mkdtempSync(join(tmpdir(), "tbc-verify-"));
  const vitestJsonPath = join(tmpDir, "vitest-report.json");
  let keepReport = false;

  try {
    for (const step of steps) {
      const isTest = step === "test";
      const stepStart = performance.now();
      const fork = FORK_STEPS.includes(step)
        ? await checkForkStep({ root: ROOT, env: process.env, step })
        : null;
      if (fork?.hit) {
        console.log(
          `verify: ${step} cached -- it passed on these fork files at ${fork.hit.writtenAt} in ${fork.hit.root}. ${FORCE_VAR}=1 runs it again.`
        );
        stepTimes.push({
          name: `${step} (cached)`,
          ms: performance.now() - stepStart,
        });
        stepsRan += 1;
        continue;
      }
      const { code, output } = isTest
        ? // "test" resolves to `vitest run` (package.json); called directly
          // here, not via `pnpm run test --`, per run()'s doc comment.
          await run(
            "pnpm",
            [
              "exec",
              "vitest",
              "run",
              "--reporter=./scripts/vitest_json_reporter.mjs",
              `--outputFile=${vitestJsonPath}`,
            ],
            { stream: true }
          )
        : await run("pnpm", ["run", step], { stream: true });
      stepTimes.push({ name: step, ms: performance.now() - stepStart });

      if (code !== 0) {
        // Matches the `&&` chain's own semantics: stop on first failure.
        // No summary on a failed run -- the failure itself is the report.
        // The test step's only reporter is JSON, so its failure is printed
        // from the report, and the report is kept for the full messages.
        if (isTest) reportVitestFailure(vitestJsonPath);
        keepReport = isTest && existsSync(vitestJsonPath);
        return { code, ran: 0, skipped: 0 };
      }

      if (isTest) {
        try {
          const report = JSON.parse(readFileSync(vitestJsonPath, "utf8"));
          vitestSkips = extractVitestSkips(report);
        } catch (err) {
          // Without the report the run's test and skip counts are unknown,
          // so it fails everywhere, opt-out and CI included (ticket 408,
          // defect 4).
          console.error(
            `run_verify.mjs: could not read vitest's JSON report at ${vitestJsonPath}: ${err}\nverify: failed -- the test and skip counts are unknown without it.`
          );
          return { code: 1, ran: 0, skipped: 0 };
        }
        stepsRan += 1;
      } else {
        const skips = extractPythonSkips(output);
        if (skips.length > 0) {
          pythonSkips.push(...skips);
        } else {
          stepsRan += 1;
          if (fork) {
            await recordForkStep({
              root: ROOT,
              env: process.env,
              step,
              key: fork.key,
            });
          }
        }
      }
    }

    let layout = null;
    const layoutStart = performance.now();
    try {
      const { output } = await run("python", [
        "scripts/check_layout_gate.py",
        "--preview-skip",
      ]);
      const line = output
        .split("\n")
        .find((l) => l.trim().startsWith("layout:"));
      if (line) layout = line.trim();
    } catch (err) {
      console.error(
        `run_verify.mjs: could not preview the layout gate: ${err}`
      );
    }

    stepTimes.push({
      name: "layout preview",
      ms: performance.now() - layoutStart,
    });

    const ran = stepsRan + vitestSkips.ran;
    const skipped = pythonSkips.length + vitestSkips.skipped;
    console.log(
      "\n" +
        formatSummary({
          pythonSkips,
          vitest: {
            ran,
            skipped: vitestSkips.skipped,
            reasons: vitestSkips.reasons,
          },
          layout,
          times: {
            steps: stepTimes,
            totalMs: performance.now() - startedAt,
          },
        })
    );

    const skipFailure = skipGuard({
      pythonSkipCount: pythonSkips.length,
      vitestSkipCount: vitestSkips.skipped,
      env: process.env,
      withoutFork,
    });
    if (skipFailure) {
      console.error(`\n${skipFailure}`);
      return { code: 1, ran, skipped };
    }
    return { code: 0, ran, skipped };
  } finally {
    if (!keepReport) rmSync(tmpDir, { recursive: true, force: true });
  }
}

/** Prints the failed tests from vitest's JSON report, and where it is. */
function reportVitestFailure(jsonPath) {
  let failures = "";
  try {
    const report = JSON.parse(readFileSync(jsonPath, "utf8"));
    failures = formatVitestFailures(report, ROOT);
  } catch (err) {
    console.error(
      `\nrun_verify.mjs: vitest failed and its JSON report at ${jsonPath} could not be read: ${err}`
    );
    return;
  }
  console.error(
    `\n${failures || "vitest exited nonzero, but its JSON report lists no failed test or file."}\nFull JSON report: ${jsonPath}`
  );
}

main();

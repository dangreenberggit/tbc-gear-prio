/**
 * rankUpgrades — the deep module interface (PLAN.md §4).
 * Stages sit behind this; callers only see RankInput → Ranking.
 */

import {
  fillEmptyCandidateGems,
  gemContext,
  metaSocketUnpriced,
  missingMetaPreferenceNote,
  type FillEmptyOpts,
  type GemContext,
} from "./candidate-gems.js";
import { orderCandidatesByEp } from "./candidate-order.js";
import { migrateGemsToItem } from "./migrate-gems.js";
import { promisePool } from "./promise-pool.js";
import { compose } from "./compose.js";
import {
  contentHashOf,
  ENGINE_VERSION,
  type HashedGearItem,
} from "./content-hash.js";
import {
  capStateFrom,
  hitRegression,
  isHitDriven,
  statDeltaBetween,
  type CapState,
} from "./caps.js";
import { CUTOFF, meetsCutoff, type Cutoff } from "./cutoff.js";
import { skeletonPresetIdFor } from "./spec-registry.js";
import {
  buildStandingAssumptions,
  substitutionsFromMetaRepair,
  type Assumptions,
  type Substitution,
} from "./disclosure.js";
import { findMetaGemId, gemsForPhase, getGem, type GemEntry } from "./gems.js";
import { enchantAppliesToItem } from "./enchants.js";
import {
  equipmentFromLoggedGear,
  socketedItemsFromLoggedGear,
} from "./logged-gear.js";
import {
  MetaRepairError,
  repairAndMinimize,
  type MetaRepairSwap,
  type SocketedItem,
} from "./meta-repair.js";
import { isKaelTempLegendary } from "./kael-temp.js";
import {
  filterPoolByPhase,
  mainHandLeavesOffHandFree,
  offHandBlockedEntries,
  oneHandBlockedEntries,
  simSlotsForPoolSlot,
  type ItemSource,
  type PoolEntry,
  type SimSlotName,
} from "./pool.js";
import type { FightSummary, GearSource } from "./seams/gear-source.js";
import {
  simCacheKey,
  type RaidSimRequest,
  type SimObservation,
  type SimRunOpts,
  type SimRunner,
} from "./seams/sim-runner.js";
import type { Store } from "./seams/store.js";
import {
  assertUsableSeeds,
  DegenerateSeedsError,
  replicateSeeds,
  pairedReplicateSe,
  PAIRED_REPLICATE_TOP_N,
  usesPairedReplication,
} from "./se.js";
import { setBreakNote } from "./set-bonus.js";
import {
  brokenSetBonuses,
  computeSynergy,
  isBonusImplemented,
  nextMeasurableThreshold,
  selectPackage,
  setCounts,
  setLabel,
  SET_THRESHOLDS,
  type BrokenSetBonus,
  type DpsSample,
  type IndividualDelta,
  type SelfSetConfound,
  type SetThreshold,
  type UnmeasuredReason,
} from "./set-value.js";
import {
  plausibilityWarnings,
  type PlausibilityWarning,
} from "./plausibility.js";
import type { WornUnrankableItem } from "./dead-slots.js";
import { getItem } from "./items.js";
import { HandType } from "./proto/common_pb.js";
import { classifySpec, matchesRequestedSpec, treeName } from "./spec.js";
import { SIM_ORDER, type SimItemSpec } from "./slots.js";
import type {
  CharacterRef,
  ContentPhase,
  DetectedSpecId,
  FightRef,
  Race,
  SpecId,
} from "./types.js";

export type RankInput = {
  character: CharacterRef;
  spec: SpecId;
  maxPhase: ContentPhase;
  fight?: FightRef;
  race?: Race;
  iterations?: number;
  seeds?: number[];
  /**
   * Keeps the first N candidates of the EP ordering, plus every owned row
   * regardless of N (§5.1.1). `undefined` means "no cap" — hashed
   * identically to a cap equal to the eligible set's size
   * (content-hash.ts).
   */
  candidateCap?: number;
};

export type Deps = {
  gear: GearSource;
  sim: SimRunner;
  store: Store;
  clock: () => Date;
  /** Golden RaidSimRequest skeleton for this spec/tier (CLI loads from disk). */
  raidSimSkeleton: RaidSimRequest;
  /** Sparse or dense EP weights for meta repair (PLAN.md §9). */
  epWeights: Readonly<Record<string, number>> | readonly number[];
  /** Optional override; defaults to gemsForPhase(input.maxPhase). */
  gemPalette?: readonly GemEntry[];
  /** Curated (or test) candidate pool — filtered by maxPhase inside. */
  pool?: readonly PoolEntry[];
  /**
   * Per-request item rows for the sim's database (ticket 212). Data, not a
   * port: synchronous, no I/O, nothing to record — same family as `pool` and
   * `epWeights` (PLAN.md §5 names the three seams; these are not among them).
   *
   * The browser needs it because its WASM sim is built without `with_db`, so
   * the registry is filled per request; a candidate is never worn, so the
   * skeleton's own database never describes it. CLI callers omit it —
   * `wowsimcli` is built `with_db` — and composed requests then stay
   * byte-identical to today's.
   */
  simDatabaseFor?: (
    equipment: readonly SimItemSpec[]
  ) => Readonly<Record<string, unknown>> | undefined;
  /**
   * How many candidate sims may be in flight at once (candidate-pool.md
   * §5.1.2). A plain scalar, not a ranking input — it changes how fast a
   * run goes, never what it returns, so it stays out of the content hash.
   * Defaults to 1 (today's serial behaviour) when omitted.
   */
  concurrency?: number;
  /**
   * Stop signal (candidate-pool.md §5.1.4). On abort, in-flight sims finish
   * and the run returns a `PartialRanking` (`complete: false`); no further
   * candidates are dispatched.
   */
  signal?: AbortSignal;
};

export type Progress =
  | { stage: "resolving" }
  | { stage: "reading-gear" }
  | { stage: "composing" }
  | { stage: "building-pool" }
  /**
   * `total` counts sims (baseline + candidates + paired replicas), not rows.
   * `candidates` is the number of candidates that will be simmed, carried
   * only on the first emission of the stage, so a UI can size a skeleton
   * list once the cap has decided. A candidate can finish with no row, so
   * the count is an upper bound on the rows that arrive.
   *
   * The first total is a budget: it counts replicas for up to
   * `PAIRED_REPLICATE_TOP_N` rows before the run knows how many rows clear
   * the cutoff. The first `simming` after `ranking` repeats `done` with the
   * exact total, and a run that is not stopped ends on `done === total`
   * (ticket 566).
   */
  | {
      stage: "simming";
      done: number;
      total: number;
      candidates?: number;
    }
  /**
   * A single candidate's row finished — fired as each sim completes, before
   * the "ranking" stage, so a caller can fill a skeleton row incrementally
   * rather than waiting for the whole run (candidate-pool.md §5.1.5). No
   * `stage` field: this is a side channel alongside the stage sequence
   * above, not a replacement for the "simming" done/total updates.
   */
  | { kind: "row"; row: RankedItem }
  | { stage: "ranking" };

export type RankErrorKind =
  | "character-not-found"
  | "no-qualifying-fight"
  | "gear-unreadable"
  | "meta-unsolvable"
  /**
   * The resolved fight's talents classify as a spec other than the one asked
   * for — the character's off-spec night (carry-forward 61). Refusing beats
   * ranking it: the sim would run tank gear against ret's preset and EP
   * weights and return a confident, wrong list with no error anywhere.
   */
  | "spec-mismatch"
  | "sim-failed"
  | "wcl-budget-exhausted"
  | "not-implemented"
  /**
   * A fault in our own code or in a dependency, rather than in the character,
   * the log or the sim: a slot-mapping disagreement, a store write that
   * failed. Distinct because reporting these as `sim-failed` tells an operator
   * the sim is broken and sends them to the wrong place.
   */
  | "internal";

export class RankError extends Error {
  readonly kind: RankErrorKind;

  constructor(kind: RankErrorKind, message: string) {
    super(message);
    this.name = "RankError";
    this.kind = kind;
  }
}

export type RankedItem = {
  rank: number | null;
  itemId: number;
  name: string;
  slot: PoolEntry["slot"];
  /**
   * Which sim slot the best delta came from, for the paired slots — the
   * `finger1` / `trinket2` name from `simSlotsForPoolSlot`, not an "a"/"b"
   * that leaves the reader guessing which ring is meant. Absent for
   * single-slot items.
   */
  slotChoice?: SimSlotName;
  source: ItemSource;
  /** Full provenance when the pool row carried multiple sources. */
  sources?: ItemSource[];
  deltaDps: number;
  deltaPct: number;
  se: number;
  seMethod: "independent" | "paired-replicate";
  /**
   * `false` only on a row Stop left unsimmed (candidate-pool.md §5.1.4) —
   * absent otherwise, never `true`. An ordinary complete run omits the
   * field, so a reader can separate a skipped row from an old `Ranking`
   * that predates Stop. Such a row's `deltaDps`/`se`/etc. are placeholders,
   * excluded from cutoff classification and tie groups.
   */
  simmed?: false;
  bisTags: Array<"BiS" | "Alt" | "Realistic">;
  /** Every pinned upstream gear set equipping this item, any phase. */
  curatedSets?: string[];
  /**
   * The current-phase sets behind a `BiS` tag. Rendered instead of a bare
   * `BiS` pill so the badge names the phase it is BiS *for* — upstream scopes
   * BiS per phase and there is no absolute BiS (carry-forward 47 §1).
   */
  bisSets?: string[];
  /**
   * Most of this item's stat gain is hit rating, and the player is under the
   * hit cap. Not modelling stat combinations is correct per §2's scoping rule
   * (§4); this flag is here because correct-but-misleading is still
   * misleading — the item stops being an upgrade once the cap is crossed.
   */
  hitDriven?: boolean;
  /**
   * This item is an upgrade that nonetheless *loses* hit rating while the
   * player is under the cap — the mirror of `hitDriven`, and the case the
   * report used to flag a hit gap and then quietly widen it (carry-forward 47).
   * `lost` is the rating given up; `gapAfter` is the resulting distance to cap.
   */
  hitRegression?: { lost: number; gapAfter: number };
  setBonusNote?: string;
  /**
   * Gems meta repair recoloured on *other* worn items to activate this
   * candidate's meta — the per-row half of PLAN.md §9 policy item 5
   * (ticket 107). Absent, never an empty array, when the swap needed no
   * adjustment: a row carrying `[]` reads as a disclosure that was considered
   * and came back empty, which is a different claim from "nothing to
   * disclose" only when the field is present.
   */
  gemSubstitutions?: Array<{
    itemId: number;
    socketIndex: number;
    from: number;
    to: number;
  }>;
  /**
   * Worn items this swap takes off beyond the one it replaces — today only the
   * off-hand item a two-handed main-hand candidate leaves no room for (ticket
   * 350). Without it a two-item change reads as a one-item swap, which is the
   * exact objection the off-hand guard's comment raises about the mirror case.
   *
   * Absent, never an empty array, when the swap removes nothing else — the
   * same convention `gemSubstitutions` follows, and for the same reason: a row
   * carrying `[]` reads as a disclosure that was considered and came back
   * empty, which is a different claim from "nothing to disclose".
   */
  removedItems?: Array<{ itemId: number; slot: SimSlotName }>;
  /**
   * This row's delta was measured with the candidate's meta socket empty —
   * the ranked spec has no recorded meta preference (`preferredMetasFor`),
   * so no gem was seated and the price omits a meta's stats and effect. The
   * per-row half of `missingMetaPreferenceNote`'s run-level disclosure.
   */
  emptyMetaSocket?: boolean;
  owned?: boolean;
  belowCutoff: boolean;
  /**
   * Present when this item's set has any measured/attempted `SetBonusValue`
   * (spec §3) — including the crossing case, so a renderer can say "completes
   * 2pc (included in delta)" instead of silently having nothing to say.
   */
  setContext?: SetContext;
};

export type SetContext = {
  setId: number;
  setName: string;
  piecesWornBefore: number;
  piecesAfterSwap: number;
  nextThreshold: SetThreshold | null;
  /** True ⇒ the bonus is already inside `deltaDps`; no `prospectiveBonusDps`. */
  crossesThreshold: boolean;
  prospectiveBonusDps?: number;
  /**
   * Other sets the measured package displaced, carried from the source
   * `SetBonusValue.breaks`. Non-empty ⇒ `prospectiveBonusDps` is confounded:
   * the lost bonus is charged once in `packageDelta` but k times across
   * `Σ singles`, inflating by `(k−1)·B` with no way to separate it after the
   * fact. Such a figure is disclosed but never ranked on — ticket 90.
   */
  prospectiveBonusBreaks?: BrokenSetBonus[];
  /**
   * The set's measured completion packages, one entry per measured threshold,
   * smallest first — present when the item's id appears in any of them
   * (owner decisions, 2026-08-10 and 2026-08-11; spec §4).
   *
   * Every measured threshold rides along, not just the largest. Ticket 118:
   * the largest-threshold-first rule meant a positive 2pc package reached no
   * row whenever the 4pc measured negative — on the ret artifact every
   * Lightbringer row carried -6.83 while +11.31 was visible only in the
   * panel. Both figures are data; the reader sees them side by side, and
   * package mode sorts by the best of them.
   *
   * Membership is keyed on `packageItemIds` rather than on `nextThreshold`
   * because the two disagree exactly where the feature matters: at 0 pieces
   * worn every single swap sits at `piecesAfterSwap === 1`, so
   * `nextThreshold` pins to an implemented 2pc and a threshold-keyed lookup
   * reaches only the 2pc package's members (ADR-0023's ticket-91 case). The
   * four-piece package's other members would get nothing.
   *
   * `deltaDps` is `SetBonusValue.packageDeltaDps` — one sim of the assembled
   * package against the baseline, with any broken set's cost already inside the
   * measurement. It is deliberately **not** `bonusDps`, the derived
   * `packageDelta − Σ singles` split that includes the `(k−1)·B` inflation
   * ticket 90 suppresses from ranking.
   */
  packages?: SetPackageContext[];
};

export type SetPackageContext = {
  threshold: SetThreshold;
  /** `SetBonusValue.packageDeltaDps`: sim-measured, breaks netted in. */
  deltaDps: number;
  /** The package's members, canonical-slot order — this row among them. */
  itemIds: number[];
  /** How many pieces the package assembles, for the row's label. */
  piecesNeeded: number;
};

export type SetBonusValue = {
  setId: number;
  setName: string;
  threshold: SetThreshold;
  piecesWorn: number;
  packageItemIds: number[];
  packageDeltaDps: number;
  bonusDps?: number;
  se?: number;
  unmeasured?: UnmeasuredReason;
  /**
   * Other sets' implemented thresholds this package drops below. Present only
   * when non-empty. `bonusDps` nets the loss in and cannot separate it, so a
   * reader must see it rather than read the number as the bonus alone.
   */
  breaks?: BrokenSetBonus[];
  /**
   * Present when this bonus was computed with its own lower threshold's term
   * missing — the lower threshold was `unmeasurable-at-this-worn-count` for
   * the same set, so `computeSynergy` subtracted nothing where it should have
   * subtracted that bonus (ticket 119 anomaly A, disclosed per ticket 127).
   * The arithmetic is unchanged; this only names what `bonusDps` is missing.
   */
  selfConfound?: SelfSetConfound;
  /**
   * Gem swaps meta repair had to make on *other* worn items to price this
   * package, accumulated over every piece the package adds (ticket 144).
   *
   * The same disclosure `RankedItem.gemSubstitutions` records for single-item
   * rows. PLAN.md §9 policy item 5 is written over adjustments generally, but
   * the package arm went through `equipmentForCandidateSwap`, which discards
   * the swap list, so these rows stayed silent where the policy says they
   * should speak. Absent, never an empty array, when the package needed no
   * adjustment — same reasoning as the per-row field.
   */
  gemSubstitutions?: Array<{
    itemId: number;
    /** Equipment-array position: two worn rings share an id but not this. */
    itemIndex: number;
    socketIndex: number;
    from: number;
    to: number;
  }>;
};

/**
 * Which fight answered this run, and by which route (PLAN.md §4).
 *
 * `route` is the part with teeth. A caller cannot otherwise tell a ranked
 * resolve from the report-events fallback, and the two carry different
 * confidence — the fallback walks a report's fights rather than a ranked
 * parse, so it can land on a fight the character performed unusually in.
 * Surfacing it is what lets a UI say which one it got.
 */
export type ResolvedFight = {
  reportCode: string;
  fightId: number;
  /** Absent when the source did not describe this fight — see `killedAt`. */
  encounterName?: string;
  /**
   * Absent when the capture cannot supply one. Optional rather than `""`,
   * because an empty string is indistinguishable from a real value that
   * failed to format, and a UI rendering it would print a blank where it
   * meant "unknown". A raw report gives fight times as offsets from the
   * report's own start, so deriving a wall clock needs a field
   * `wcl_probe.py --raw-out` does not persist — inventing one would put a
   * fabricated date on a fixture whose whole job is being real.
   */
  killedAt?: string;
  route: FightSummary["route"];
  /** Carried from `FightSummary` so the caller can disclose it (§5.4). */
  confidence?: number;
  /** Carried from `FightSummary`; absent means never measured, not zero. */
  salvationUptime?: number;
};

export type Ranking = {
  contentHash: string;
  cutoff: Cutoff;
  /** Which fight answered, and by which route. */
  fight: ResolvedFight;
  baseline: { dps: number; stdev: number; metaAdjusted: boolean };
  assumptions: Assumptions;
  substitutions: Substitution[];
  /** Required by §4 — a Ranking you can't audit is not a Ranking. */
  caps: CapState;
  items: RankedItem[];
  /** Completion-package synergy per (set, threshold) — spec §2.2. */
  setBonuses?: SetBonusValue[];
  /**
   * Sanity checks that fired on this run (ticket 98). Computed here rather
   * than at render time because both need the worn `equipment`, which a
   * `Ranking` does not carry. Present only when non-empty.
   */
  plausibilityWarnings?: PlausibilityWarning[];
  /**
   * `true` unless Stop cut this run short (candidate-pool.md §5.1.4).
   *
   * The literal type does real work at every consumer that names `Ranking`
   * in its signature — `applyView` (view.ts) will not accept a
   * `PartialRanking`, and `cli.ts` must assert rather than narrow. It does
   * **not** guard the ranking cache: `Store.put<T>` (seams/store.ts:39) is
   * generic, so `store.put(rankingCacheKey(hash), partial)` type-checks
   * fine. The only thing keeping a partial out of the cache is the
   * `if (aborted) return partial` branch below, which returns before the
   * write — a runtime check, so treat it as one and do not remove it on the
   * theory that the type covers you.
   */
  complete: true;
};

/**
 * What `rankUpgrades` returns when `Deps.signal` aborts mid-run
 * (candidate-pool.md §5.1.4). Rows Stop never reached carry
 * `simmed: false` and are excluded from `rank`/cutoff classification and
 * tie groups; per-sim cache rows for whatever did complete are still
 * written, so a re-run resumes cheaply. Never written to the ranking
 * cache — only a `complete: true` `Ranking` is.
 */
export type PartialRanking = Omit<Ranking, "complete"> & { complete: false };

/** The best of a candidate's slot attempts, before it becomes a `RankedItem`. */
type BestSwap = {
  deltaDps: number;
  stdev: number;
  /**
   * The winning slot's composed request, kept so paired replication can re-sim
   * *this* candidate under further seeds without recomposing the swap.
   * Recomposing is a second construction of the same object, and a chance for
   * the replicated arm to measure something the ranked delta never came from.
   */
  request: RaidSimRequest;
  slotChoice?: SimSlotName;
  /** The SIM_ORDER index the winning attempt swapped, for set-package selection. */
  slotIndex: number;
  setBonusNote?: string;
  hitDriven: boolean;
  hitRegression: { lost: number; gapAfter: number } | null;
  /** Repair swaps on other worn items, per the winning slot attempt (107). */
  repairSwaps: readonly MetaRepairSwap[];
  /** Worn items the winning attempt took off beyond the swap itself (350). */
  removed: readonly { slotIndex: number; itemId: number }[];
  /**
   * The gems the winning attempt actually priced the candidate with, so a
   * disclosure can describe what was measured rather than what the socket
   * colours imply (ticket 139).
   */
  candidateGems: readonly number[];
};

const DEFAULT_ITERATIONS = 3000;
/**
 * Five distinct seeds, because `usesPairedReplication` is what switches §10
 * Stage 2 on and it keys off `seeds.length > 1` (`se.ts`). A single default
 * seed left the whole paired-replicate path implemented, tested and dead: no
 * caller passes `seeds`, so `replicateTopItems` returned at its first line on
 * every real run and the shortlist shipped the Stage 1 `independent` SE that
 * §10:705 records as overstating a shared-seed delta's variance.
 *
 * Spaced by the iteration count rather than pinned, because upstream seeds
 * iteration `i` from `RandomSeed + i`
 * (`vendor/tbc-new-fork/sim/core/sim.go:248-251`, gitignored — `pnpm sync:wowsims:restore`), so a run of
 * `N` iterations from seed `S` consumes the streams `S..S+N-1`. The previous
 * values 11/22/33/44/55 sat inside one run's span: at 3,000 iterations seeds
 * 11 and 22 shared 2,989 of 3,000 streams, so the five "replicates" were
 * near-copies and the SE derived from their spread was far too small —
 * `sampleSd/SE` 0.087 where independence gives ~0.9 (ticket 236,
 * `.scratch/handoffs/ticket-236-seed-spacing-measurements.md`).
 *
 * Deriving from `DEFAULT_ITERATIONS` keeps the two from drifting apart again;
 * the old constants were correct only relative to an iteration count that
 * nothing tied them to.
 */
const DEFAULT_SEED_BASE = 11;
/** §10 Stage 2 replicates across five seeds; `PAIRED_REPLICATE_TOP_N` sets who. */
const DEFAULT_SEED_COUNT = 5;

/**
 * Derived from the run's *resolved* iteration count, not from
 * `DEFAULT_ITERATIONS`. Freezing the defaults against the default iteration
 * count would rebuild the very drift this replaced: a caller passing
 * `iterations: 5000` would get seeds 3,000 apart — under-spaced, and rejected
 * by the guard on a call that used to work.
 */
function defaultSeedsFor(iterations: number): number[] {
  return replicateSeeds(DEFAULT_SEED_BASE, DEFAULT_SEED_COUNT, iterations);
}
/**
 * Hashed and disclosed from one place, so the two cannot drift apart. Both call
 * sites read this one function, so a spec reaches the content hash and the
 * assumptions drawer together or not at all.
 */
function presetIdFor(spec: SpecId): string {
  return skeletonPresetIdFor(spec);
}

export async function rankUpgrades(
  input: RankInput,
  deps: Deps,
  onProgress?: (p: Progress) => void
): Promise<Ranking | PartialRanking> {
  onProgress?.({ stage: "resolving" });
  const cutoff = CUTOFF;
  const fights = await deps.gear.findFights(input.character, input.spec);
  const maybeResolved = resolveFight(fights, input.fight);
  if (!maybeResolved) {
    throw new RankError(
      "no-qualifying-fight",
      `no qualifying fights for ${input.character.name}`
    );
  }
  // Rebound non-optional: the guard above narrows `maybeResolved`, but that
  // narrowing does not reach the nested closure that builds the `Ranking`.
  const resolved: ResolvedFight = maybeResolved;
  const fight = { reportCode: resolved.reportCode, fightId: resolved.fightId };

  onProgress?.({ stage: "reading-gear" });
  // Never a cache read here — ADR-0019 hashes what this returns. The point
  // budget is defended one layer down; see CachingGearSource.
  const logged = await deps.gear.readGear(fight);

  // carry-forward 61: this is the check the resolution path was skipping.
  //
  // Refuse only on a *positive* reading that the fight is some other build.
  // Two cases qualify, and the second is the one ticket 04 actually hit:
  // `matches: false` with a named `detected`, and `unsupported-spec` — where
  // the class is known and the favoured tree is known and simply is not this
  // spec's. A protection paladin classifies as `unsupported-spec`, not as a
  // named other spec (protection has no spec home today), so keying the
  // refusal on `detected` alone would never fire for the case that motivated
  // the ticket.
  //
  // Everything else ranks as before: no class from the source,
  // `unsupported-class`, an `ambiguous` split, or feral's
  // `needs-form-uptime` are all absence of evidence, not evidence against.
  if (logged.className !== undefined) {
    const classification = classifySpec(
      logged.className,
      logged.talentPointsByTree
    );
    const match = matchesRequestedSpec(classification, input.spec);
    const otherSpec =
      match.detected ??
      (!classification.ok && classification.reason === "unsupported-spec"
        ? `a ${treeName(logged.className, classification.treeIndex)} build`
        : undefined);
    if (!match.matches && otherSpec !== undefined) {
      throw new RankError(
        "spec-mismatch",
        `${input.character.name}'s ${resolved.encounterName} fight reads as ` +
          `${otherSpec}, not ${input.spec} (talents ` +
          `${logged.talentPointsByTree.join("/")}) — pick another fight with ` +
          `--fight, or rank the spec they actually played`
      );
    }
  }

  onProgress?.({ stage: "composing" });
  // PLAN.md §8.2 / race standing assumption: default to the preset skeleton's
  // race (ret P2 is Blood Elf), not a hardcoded Human — WCL does not carry race.
  const race = input.race ?? raceFromSkeleton(deps.raidSimSkeleton);
  // Captured before repairMeta so minimizeRegems has the player's actual
  // worn gems to restore — `socketed` below is reassigned to the repaired
  // layout in place, and once that happens the pre-repair state is gone.
  const preRepairSocketed = socketedItemsFromLoggedGear(logged);
  let socketed: SocketedItem[] = preRepairSocketed;
  let metaAdjusted = false;
  let metaSwaps: MetaRepairSwap[] = [];
  const gems = gemContext(
    deps.gemPalette ?? gemsForPhase(input.maxPhase),
    deps.epWeights,
    input.spec
  );
  try {
    const minimized = repairAndMinimize({
      items: preRepairSocketed,
      epWeights: deps.epWeights,
      palette: gems.fillPalette,
    });
    socketed = minimized.items;
    metaAdjusted = minimized.metaAdjusted;
    metaSwaps = minimized.swaps;
  } catch (err) {
    // The baseline gear is the character's own worn layout — there is no
    // fallback to fall through to, so both MetaRepairError subclasses abort
    // the whole ranking here (unlike the per-candidate path below, where a
    // repair failure on one candidate must not take the rest of the run
    // down with it).
    if (err instanceof MetaRepairError) {
      throw new RankError("meta-unsolvable", err.message);
    }
    throw err;
  }

  const equipment = applyRepairedGems(
    equipmentFromLoggedGear(logged),
    socketed
  );

  // Every request describes its own equipment in its own database, which is
  // upstream's invariant (ui/core/sim.ts:346-347). Without a resolver this is
  // exactly today's compose call, so CLI requests stay byte-identical.
  const composeFor = (forEquipment: readonly SimItemSpec[]) => {
    const database = deps.simDatabaseFor?.(forEquipment);
    return compose(deps.raidSimSkeleton, {
      name: input.character.name.toLowerCase(),
      race,
      equipment: forEquipment,
      // Spread rather than `database: undefined` — exactOptionalPropertyTypes
      // distinguishes an absent key from an explicit undefined, and compose
      // must see no key at all when there is no resolver.
      //
      // `!== undefined`, not truthiness: an empty database is a meaningful
      // answer ("this request needs no extra rows") and must be written
      // through, where `undefined` means no resolver at all — the CLI path.
      ...(database !== undefined ? { database } : {}),
    });
  };

  const request = composeFor(equipment);

  const iterations = input.iterations ?? DEFAULT_ITERATIONS;
  const seeds = input.seeds ?? defaultSeedsFor(iterations);
  // Before the job row and before any sim: a caller's bad seeds are not worth
  // a stranded `running` row or a wasted baseline run.
  try {
    assertUsableSeeds(seeds, iterations);
  } catch (err) {
    if (err instanceof DegenerateSeedsError) {
      throw new RankError("internal", err.message);
    }
    throw err;
  }
  const seed = seeds[0] ?? DEFAULT_SEED_BASE;
  const runOpts = { seed, iterations };

  onProgress?.({ stage: "building-pool" });
  const equippedIds = new Set(
    equipment.map((s) => s.id).filter((id): id is number => !!id)
  );
  const wornMainHandId = equipment[SIM_ORDER.indexOf("mainhand")]?.id;
  const mainHandIsOneHanded = mainHandLeavesOffHandFree(wornMainHandId);
  const phaseEligible = filterPoolByPhase(
    deps.pool ?? [],
    input.maxPhase
  ).filter((e) => !isKaelTempLegendary(e.itemId));
  /**
   * Off-hand-only items that cannot be placed beside the worn two-hander
   * without a two-item swap (the trade the off-hand guard in `runCandidate`
   * rejects). They leave here, before ordering, rather than at that guard:
   * by then the EP order has priced them against an empty off hand, so they
   * would take candidate-cap places, and a Stop would bring them back as
   * unsimmed placeholders. One substitution line counts them instead.
   */
  const blockedOffHand = offHandBlockedEntries(
    phaseEligible,
    input.spec,
    wornMainHandId
  );
  // One-handed weapons beside the worn two-hander: priced alone, each would
  // leave the off hand empty (`oneHandBlockedEntries`). They leave here for
  // the same reasons as the off-hand items, with their own line.
  const blockedOneHand = oneHandBlockedEntries(
    phaseEligible,
    input.spec,
    wornMainHandId
  );
  const eligible =
    blockedOffHand.length + blockedOneHand.length === 0
      ? phaseEligible
      : phaseEligible.filter(
          (e) => !blockedOffHand.includes(e) && !blockedOneHand.includes(e)
        );
  // Ordering runs before any sim, from raw stats only, so it cannot fail on
  // a candidate the sim itself would later reject. This order also decides
  // which N the cap keeps (§5.1.1).
  const ordered = orderCandidatesByEp(
    eligible,
    equipment,
    deps.epWeights,
    (itemId) => getItem(itemId)?.stats ?? [],
    input.spec
  );

  // Read once and shared with the sim cache below, so the version a result is
  // filed under is always the version it was hashed with.
  const simVersion = await deps.sim.version();

  // Hashed on every *eligible* candidate, not the post-cap set: which
  // candidates are eligible is known before any sim runs, so this is stable
  // enough to gate the cache lookup before the sim loop starts.
  // `candidateCap` is a separate hashed field (below) that narrows the
  // eligible set down to what actually gets simmed — hashing here rather
  // than at entry because the logged gear is the largest input to every
  // delta, and it is not known until readGear resolves. The check still
  // runs before the sim loop, which is the expensive part.
  const contentHash = contentHashOf({
    character: input.character,
    spec: input.spec,
    maxPhase: input.maxPhase,
    race,
    fight,
    gear: { items: logged.items as readonly HashedGearItem[] },
    candidates: ordered.map((e) => ({ itemId: e.itemId, slot: e.slot })),
    gemPaletteIds: gems.palette.map((g) => g.id),
    epWeights: deps.epWeights,
    presetId: presetIdFor(input.spec),
    skeleton: deps.raidSimSkeleton,
    iterations,
    seeds,
    simVersion,
    engineVersion: ENGINE_VERSION,
    ...(input.candidateCap !== undefined
      ? { candidateCap: input.candidateCap }
      : {}),
  });

  const cached = await deps.store.get<Ranking>(rankingCacheKey(contentHash));
  if (cached) {
    // A hit runs no sim, and ends here so a caller that opened a progress view
    // always gets a terminal event (PLAN.md §4 as amended by ADR-0019 — the
    // original "fires once" assumed a hash computable before the gear read).
    onProgress?.({ stage: "ranking" });
    return cached;
  }

  /**
   * Sims completed so far. Shared by the candidate loop and the replication
   * pass, which are sibling closures — a second counter would let the two
   * halves of one progress bar disagree.
   */
  let simsDone = 0;
  let totalSimsForProgress = 0;

  // Dedupe handle for the job API (PLAN.md §7 payoff 2): the row is keyed by
  // the same hash, so a second caller can attach rather than start a rival run.
  const job = await deps.store.job.create({ contentHash, input });
  await deps.store.job.update(job.id, { status: "running" });

  // One catch for every exit after the row exists, rather than one per throw
  // site: a stranded `running` row is a job the Stage 2 API would attach to
  // and wait on forever, and per-site handling means the next throw added
  // below re-opens that hole silently (ticket 29).
  try {
    return await rankAfterJobCreated();
  } catch (err) {
    // Best-effort: if the store is the thing that is broken, this update fails
    // too. Swallowing its error keeps the original failure — the one that
    // explains what actually went wrong — as what the caller sees.
    try {
      await deps.store.job.update(job.id, {
        status: "error",
        errorKind: err instanceof RankError ? err.kind : "internal",
        errorDetail: err instanceof Error ? err.message : String(err),
      });
    } catch {
      // deliberately ignored — see above
    }
    throw err;
  }

  async function rankAfterJobCreated(): Promise<Ranking | PartialRanking> {
    // Only `deps.sim.run` belongs inside this catch. A store read or write
    // that fails is an `internal` fault, and labelling it `sim-failed` sends
    // an operator to the wrong subsystem.
    let observation = await readCachedSim(deps, request, simVersion, runOpts);
    if (!observation) {
      try {
        observation = await deps.sim.run(request, runOpts);
      } catch (err) {
        throw new RankError(
          "sim-failed",
          err instanceof Error ? err.message : String(err)
        );
      }
      await cacheSimResult(deps, request, simVersion, runOpts, observation);
    }
    simsDone = 1;

    const baselineDps = observation.dps;
    const ranked: RankedItem[] = [];
    /**
     * The request behind each ranked row's delta, keyed by item id. Paired
     * replication re-runs exactly these under the remaining seeds; sorting
     * `ranked` reorders the rows but never this association.
     */
    const winningRequests = new Map<number, RaidSimRequest>();
    /**
     * Candidates dropped before they could be ranked. `kind` records why:
     * `sim` means the sim panicked on the composed swap, `repair` means the
     * sim never ran at all because meta repair could not activate the gem
     * layout. The distinction matters in the disclosure text — blaming the
     * sim for a gem problem sends an operator to the wrong subsystem — but
     * it is one sentence's difference over an identical set of fields, which
     * is why these were two parallel arrays (ticket 136 item 3).
     */
    const candidateSkips: CandidateSkip[] = [];
    /**
     * Every candidate's winning single-swap delta, by item id — the input
     * `selectPackage` (set-value.ts §2.2 step 1) needs to rank same-set
     * candidates by their own measured `deltaDps`. Populated alongside `best`
     * in the candidate loop below.
     */
    const individualDeltasByItemId = new Map<number, IndividualDelta>();

    // From the repaired layout, which is what the sim actually ran. Hoisted
    // above the loop because `hitDriven` prices each candidate against it.
    const talentsString = talentsStringFromRequest(request);
    const caps = capStateFrom(equipment, socketed, {
      assumedRace: race,
      spec: input.spec,
      ...(talentsString !== undefined ? { talentsString } : {}),
    });

    /**
     * Whether `runCandidate` skips placing `entry` in `slotName` rather than
     * pricing it there. A Stop placeholder asks the same question to name its
     * slot (`placeholderSlotChoice`).
     */
    const placementSkipped = (
      entry: PoolEntry,
      slotName: SimSlotName,
      slotIndex: number
    ): boolean => {
      // A one-hander is only a legal off-hand candidate if the weapon
      // already in the main hand is itself one-handed. `simSlotsForPoolSlot`
      // filters the *candidate's* hand type and knows nothing about what is
      // worn, so without this the ranker sims a one-hander into an empty off
      // hand while a two-hander stays in the main hand — a pairing the game
      // cannot equip, priced as an upgrade.
      //
      // Skipping is the minimal correct semantics. The alternative, letting
      // the off-hand pick displace the worn two-hander, prices a two-item
      // swap under a one-item row: the delta would silently include losing
      // the two-hander, which is not what the row claims. With a two-hander worn, no one-hander reaches
      // this guard (`oneHandBlockedEntries` holds them out before ordering);
      // it stays as a backstop.
      //
      // Scope: this covers a two-hander already WORN with a one-hander
      // offered for the off hand. The mirror case — a two-hander as the
      // CANDIDATE for the main hand while a one-hander plus an off-hand item
      // is worn — never reaches this test, because the guard keys on the
      // candidate's target slot. That case is ticket 350 and is handled
      // separately: clearing the worn off-hand item leaves a legal two-hander
      // build and an honest one-for-one swap, which is not the trade rejected
      // above.
      if (slotName === "offhand" && !mainHandIsOneHanded) return true;
      // A paired slot tries both placements and keeps the better one, so
      // without this an item already worn in finger2 gets swapped over
      // finger1 as well — pricing a *second copy* the game will not equip,
      // and shipping it as an upgrade for gear the player already has on
      // (carry-forward 46). Skipping leaves the identity swap as the only
      // outcome for a worn item, which is what every unpaired slot already
      // does. Written against the equipment array rather than special-cased
      // to fingers so trinkets and any later paired slot inherit it.
      //
      // Wearing a second copy of a *non-unique* ring or trinket is legal in
      // TBC, and this guard blocks that row. Ticket 308 decided it is
      // deliberately out of scope, because relaxing the guard here does not
      // produce the missing row. The candidate loop emits one row per
      // *item*, not per placement: it keeps only the best swap across slots,
      // so an unguarded second placement would not appear alongside the worn
      // item's identity swap — it would win the comparison and overwrite it,
      // turning "you already wear this" into "wear a second one" with
      // nothing in the row saying so. Producing it honestly needs a
      // per-placement row concept through the engine output, the view, and
      // the UI. The item data is already there when someone builds it: every
      // item entry has `unique`, currently read only by the gem solver.
      // Ticket 309 holds the redesign map.
      const wornAt = equipment.findIndex((spec) => spec.id === entry.itemId);
      return wornAt >= 0 && wornAt !== slotIndex;
    };

    /**
     * The slot a Stop placeholder names. A simmed weapon, ring or trinket
     * row names the slot its best swap went into; when only one placement
     * survives `placementSkipped` (a weapon one hand rules out, a ring or
     * trinket already worn in its second slot), that slot is known without
     * a sim, so the placeholder names it too and files in the same pane.
     * With two legal placements only the sim could choose, so the row
     * leaves it unset.
     */
    const placeholderSlotChoice = (
      entry: PoolEntry
    ): SimSlotName | undefined => {
      const slotNames = simSlotsForPoolSlot(
        entry.slot,
        input.spec,
        entry.itemId
      );
      if (slotNames.length < 2 && entry.slot !== "weapon") return undefined;
      const legal = slotNames.filter(
        (slotName) =>
          !placementSkipped(entry, slotName, SIM_ORDER.indexOf(slotName))
      );
      return legal.length === 1 ? legal[0] : undefined;
    };

    /**
     * One candidate's full slot-attempt loop, unchanged from the old serial
     * body except that it is now a `promisePool` task rather than one turn
     * of a `for` loop (candidate-pool.md §5.1.2) — every mutation below
     * still writes to the shared `ranked`/`candidateSkips`/
     * `individualDeltasByItemId`/`winningRequests` collections, which is
     * safe because JS interleaves at `await` points only, never inside a
     * synchronous stretch of code. Ordering downstream never depends on
     * which task finishes first: `ranked` is sorted by `deltaDps` right
     * after the pool drains, and `candidateSkips` is sorted by item id
     * before it feeds `substitutions` below — both so two runs at
     * different `concurrency` values produce byte-identical output (7.3).
     */
    async function runCandidate(entry: PoolEntry): Promise<void> {
      const owned = equippedIds.has(entry.itemId);
      const slotNames = simSlotsForPoolSlot(
        entry.slot,
        input.spec,
        entry.itemId
      );
      let best: BestSwap | null = null;

      for (let s = 0; s < slotNames.length; s++) {
        const slotName = slotNames[s]!;
        const slotIndex = SIM_ORDER.indexOf(slotName);
        // `continue` here would drop the candidate from the ranking silently —
        // the item just never appears, with no error and no substitution row.
        // Every ItemSlot resolves today, so reaching this means the mapping in
        // simSlotsForPoolSlot and slots-table.json disagree, which is a bug in
        // the table rather than anything about this character's gear.
        if (slotIndex < 0) {
          throw new Error(
            `slot mapping bug: ${entry.slot} -> ${slotName} is not in SIM_ORDER ` +
              `(item ${entry.itemId} ${entry.name})`
          );
        }
        if (placementSkipped(entry, slotName, slotIndex)) continue;
        let swapped: SimItemSpec[];
        let repairSwaps: readonly MetaRepairSwap[];
        let removed: readonly { slotIndex: number; itemId: number }[];
        try {
          const outcome = candidateSwapWithRepairs(
            equipment,
            slotIndex,
            entry.itemId,
            gems
          );
          swapped = outcome.equipment;
          repairSwaps = outcome.swaps;
          removed = outcome.removed;
        } catch (err) {
          // A repair failure is a fact about this one candidate's gem layout,
          // not about the character or the rest of the pool — it must skip
          // this slot attempt exactly like a sim panic does below, not take
          // the whole ranking down (review-corrections.md item 4).
          if (!(err instanceof MetaRepairError)) throw err;
          candidateSkips.push({
            kind: "repair",
            itemId: entry.itemId,
            name: entry.name,
            slot: slotName,
            reason: err.message,
          });
          continue;
        }
        const candReq = composeFor(swapped);
        // Outside the catch below: only a failing *sim* may skip a candidate.
        // A failing store read routed in there would push a `sim`-kind skip
        // blaming the sim, drop the item, and return a ranking one place
        // short with no error anywhere.
        let candObs = await readCachedSim(deps, candReq, simVersion, runOpts);
        if (!candObs) {
          try {
            candObs = await deps.sim.run(candReq, runOpts);
          } catch (err) {
            // Class-locked item effects (e.g. hunter set bonuses on mail) can panic
            // wowsimcli when equipped on ret — skip this slot attempt. Recorded
            // rather than swallowed: a candidate that never simmed must not be
            // indistinguishable from one that simmed badly.
            candidateSkips.push({
              kind: "sim",
              itemId: entry.itemId,
              name: entry.name,
              slot: slotName,
              reason: err instanceof Error ? err.message : String(err),
            });
            continue;
          }
          await cacheSimResult(deps, candReq, simVersion, runOpts, candObs);
        }
        const deltaDps = candObs.dps - baselineDps;
        const note = setBreakNote(equipment, slotIndex, entry.itemId);
        if (!best || deltaDps > best.deltaDps) {
          const statDelta = statDeltaBetween(equipment, swapped);
          const next: BestSwap = {
            deltaDps,
            stdev: candObs.stdev,
            request: candReq,
            slotIndex,
            hitDriven: isHitDriven(
              statDelta,
              caps.hit,
              { deltaDps },
              input.spec
            ),
            hitRegression: hitRegression(
              statDelta,
              caps.hit,
              { deltaDps },
              input.spec
            ),
            repairSwaps,
            removed,
            candidateGems: swapped[slotIndex]?.gems ?? [],
          };
          // Every weapon row names its hand: `"weapon"` alone cannot say
          // whether a non-dual-wield spec's row is a main-hand or an off-hand
          // item, and readers that fall back to the slot's first placement
          // would label a shield "Main Hand".
          if (slotNames.length > 1 || entry.slot === "weapon") {
            next.slotChoice = slotName;
          }
          if (note) next.setBonusNote = note;
          best = next;
        }
      }

      simsDone += 1;
      onProgress?.({ stage: "simming", done: simsDone, total: totalSims });

      if (!best) return;

      // Recorded before the cutoff/rank logic below: package selection needs
      // every candidate's own measured delta, including below-cutoff rows —
      // a set piece that is individually a downgrade can still be the best
      // available filler for a completion package (V0b: all four Thunderheart
      // singles were negative, and the package was still worth +91.68 DPS).
      individualDeltasByItemId.set(entry.itemId, {
        itemId: entry.itemId,
        slotIndex: best.slotIndex,
        deltaDps: best.deltaDps,
        se: best.stdev / Math.sqrt(iterations),
      });

      const deltaPct =
        baselineDps === 0 ? 0 : (best.deltaDps / baselineDps) * 100;
      const belowCutoff = !meetsCutoff(best.deltaDps, cutoff);
      const item: RankedItem = {
        rank: null,
        itemId: entry.itemId,
        name: entry.name,
        slot: entry.slot,
        source: entry.source,
        deltaDps: best.deltaDps,
        deltaPct,
        // PLAN.md §10 Stage 1: independent SE of the mean = stdev / √n
        se: best.stdev / Math.sqrt(iterations),
        seMethod: "independent",
        bisTags: entry.bisTags ?? [],
        ...(entry.curatedSets ? { curatedSets: entry.curatedSets } : {}),
        ...(entry.bisSets ? { bisSets: entry.bisSets } : {}),
        belowCutoff,
      };
      if (entry.sources) item.sources = entry.sources;
      if (best.hitDriven) item.hitDriven = true;
      if (best.hitRegression) item.hitRegression = best.hitRegression;
      if (best.slotChoice) item.slotChoice = best.slotChoice;
      if (best.setBonusNote) item.setBonusNote = best.setBonusNote;
      if (best.repairSwaps.length > 0) {
        item.gemSubstitutions = best.repairSwaps.map((s) => ({
          itemId: s.itemId,
          socketIndex: s.socketIndex,
          from: s.from,
          to: s.to,
        }));
      }
      if (best.removed.length > 0) {
        item.removedItems = best.removed.map((r) => ({
          itemId: r.itemId,
          slot: SIM_ORDER[r.slotIndex] as SimSlotName,
        }));
      }
      if (owned) item.owned = true;
      if (metaSocketUnpriced(entry.itemId, best.candidateGems, gems.spec)) {
        item.emptyMetaSocket = true;
      }
      ranked.push(item);
      winningRequests.set(entry.itemId, best.request);
      onProgress?.({ kind: "row", row: item });
    }

    // Every eligible candidate gets a full-iteration sim; the cap keeps the
    // first N of the EP order plus every owned row regardless of N (§5.1.1).
    const cap = input.candidateCap ?? ordered.length;
    const simCandidates = ordered.filter(
      (e, i) => i < cap || equippedIds.has(e.itemId)
    );

    // Counted here, after the cap decides the full-iteration set. A budget
    // until `replicateTopItems` restates it with the rows it re-sims.
    const replicaSims = usesPairedReplication(seeds)
      ? (seeds.length - 1) *
        (1 + Math.min(PAIRED_REPLICATE_TOP_N, simCandidates.length))
      : 0;
    const totalSims = 1 + simCandidates.length + replicaSims;
    totalSimsForProgress = totalSims;
    onProgress?.({
      stage: "simming",
      done: simsDone,
      total: totalSims,
      candidates: simCandidates.length,
    });

    // Stop (candidate-pool.md §5.1.4): candidates not yet dispatched when
    // `signal` aborts are simply never started — `promisePool` stops
    // pulling new tasks once it observes the abort, so this is a plain
    // pre-dispatch filter rather than cooperative cancellation of tasks
    // already in flight. Read once so an abort mid-dispatch is a clean cut
    // rather than a race between this check and the pool's own loop.
    const signal = deps.signal;
    const dispatchedCandidates = signal?.aborted ? [] : simCandidates;
    const tasks = dispatchedCandidates.map(
      (entry) => () => runCandidate(entry)
    );
    const concurrency = deps.concurrency ?? 1;
    let aborted = signal?.aborted ?? false;
    if (tasks.length > 0) {
      if (signal !== undefined) {
        // A cooperative check between dispatches, not preemption of a task
        // already running — promisePool's own dispatch loop calls this
        // between tasks, so nothing in flight is torn down mid-sim.
        await promisePool(
          tasks.map((task) => async () => {
            if (signal.aborted) {
              aborted = true;
              return;
            }
            await task();
          }),
          concurrency
        );
      } else {
        await promisePool(tasks, concurrency);
      }
    }
    // Re-read after the pool drains: an abort raised while the *last* task
    // was in flight skips nothing, so the loop above never sets the flag,
    // yet the run must still stop before replication and set packages
    // (§5.1.4 — completeness is "the whole flow ran", not "all candidates
    // ran").
    if (signal?.aborted) aborted = true;
    // A candidate the sim panicked on is already dropped and disclosed in
    // `substitutions` (ticket 122), and it never reaches
    // `individualDeltasByItemId` either — so filtering on that map alone
    // would re-add it here as a Stop placeholder, and the ranking would
    // both say it was dropped for a sim failure and show it as unsimmed.
    const skippedIds = new Set(candidateSkips.map((s) => s.itemId));
    const unsimmedCandidates = aborted
      ? simCandidates.filter(
          (c) =>
            !individualDeltasByItemId.has(c.itemId) && !skippedIds.has(c.itemId)
        )
      : [];
    for (const entry of unsimmedCandidates) {
      const slotChoice = placeholderSlotChoice(entry);
      // A row Stop never reached — placeholder numbers so the row stays a
      // valid RankedItem, but `simmed: false` pulls it out of cutoff
      // classification and tie groups below rather than letting a zeroed
      // deltaDps masquerade as a measured one.
      ranked.push({
        rank: null,
        itemId: entry.itemId,
        name: entry.name,
        slot: entry.slot,
        ...(slotChoice ? { slotChoice } : {}),
        source: entry.source,
        deltaDps: 0,
        deltaPct: 0,
        se: 0,
        seMethod: "independent",
        simmed: false,
        bisTags: entry.bisTags ?? [],
        ...(entry.curatedSets ? { curatedSets: entry.curatedSets } : {}),
        ...(entry.bisSets ? { bisSets: entry.bisSets } : {}),
        belowCutoff: false,
        ...(entry.sources ? { sources: entry.sources } : {}),
        ...(equippedIds.has(entry.itemId) ? { owned: true } : {}),
      });
    }
    // Deterministic regardless of completion order, so `substitutions`
    // below reads the same on every run at every `concurrency` (7.3).
    candidateSkips.sort((a, b) => a.itemId - b.itemId);

    /**
     * Package-level sim failures (Finding 5): a whole completion package has
     * no single item to blame, and its `setId` must never masquerade as an
     * `itemId` in the per-candidate `candidateSkips` layout — so this is a
     * distinct collection, named by set + threshold, folded into
     * `substitutions` alongside it rather than forced into that layout.
     */
    const packageSimSkips: {
      setId: number;
      setName: string;
      threshold: SetThreshold;
      reason: string;
    }[] = [];

    // Set-bonus packages and paired replication both dispatch further sims
    // for refinement, not for coverage — Stop's contract is "finish
    // in-flight and stop", so once aborted, neither runs; what already
    // simmed stands, and the unsimmed rows stay honestly unsimmed rather
    // than pulling more work in behind the caller's back.
    const setBonuses = aborted
      ? []
      : await buildSetBonuses(
          deps,
          simCandidates,
          equipment,
          gems,
          race,
          input,
          composeFor,
          individualDeltasByItemId,
          { dps: baselineDps, se: observation.stdev / Math.sqrt(iterations) },
          simVersion,
          runOpts,
          packageSimSkips
        );
    if (setBonuses.length > 0) applySetContext(ranked, setBonuses, equipment);

    onProgress?.({ stage: "ranking" });
    // Sorted first so replication can pick the contested top of the list, then
    // sorted again below — replication rewrites the very `deltaDps` this order
    // is built from, so ranking before it would freeze the ordering the
    // refinement exists to correct. Unsimmed rows sort last regardless of
    // their placeholder deltaDps (0), so an aborted run's honest-but-unsimmed
    // rows never crowd out real deltas at the top of the list.
    const bySimmedThenDelta = (a: RankedItem, b: RankedItem): number => {
      if (a.simmed === false && b.simmed !== false) return 1;
      if (b.simmed === false && a.simmed !== false) return -1;
      return b.deltaDps - a.deltaDps;
    };
    ranked.sort(bySimmedThenDelta);
    if (!aborted) await replicateTopItems(ranked, winningRequests, baselineDps);
    ranked.sort(bySimmedThenDelta);

    let rank = 1;
    for (const item of ranked) {
      // Stop left this row unsimmed — excluded from cutoff classification
      // and tie groups (candidate-pool.md §5.1.4): there is no measured
      // delta to classify or group.
      if (item.simmed === false) {
        item.rank = null;
        continue;
      }
      if (item.belowCutoff) {
        item.rank = null;
      } else {
        item.rank = rank;
        rank += 1;
      }
    }

    // Worn items that never became a row at all: absent from `candidates` for
    // their slot (ticket 163 — `assemble_universe.py`'s no-source rule can
    // exclude a D7-eligible item entirely, so it survives gear-fetch and
    // `data/items/index.json` but never reaches the pool). `equippedIds` was
    // built from the same `equipment` array `ranked` is scored against, so an
    // id present there but never seen in `ranked` did not skip ranking for
    // some other reason (belowCutoff rows are still in `ranked`) — it was
    // never a candidate to begin with. Resolved through `getItem`, the same
    // item index the pool itself is built from, so the slot named here is the
    // pool bucket the item would belong to if it were in the pool.
    const rankedItemIds = new Set(ranked.map((i) => i.itemId));
    const wornUnrankable: WornUnrankableItem[] = [];
    for (const id of equippedIds) {
      if (rankedItemIds.has(id)) continue;
      const item = getItem(id);
      // No index entry either: covered by `unknown-item`/`unidentified-worn-
      // item` already, not this — `worn-unrankable` states a slot for the
      // reader, and inventing one for an item this repo cannot identify at
      // all would assert more than is known.
      if (!item) continue;
      wornUnrankable.push({ itemId: id, itemName: item.name, slot: item.slot });
    }

    // Run over the finished rows and the final `setBonuses`, so a warning
    // describes what the report will actually show rather than an intermediate.
    const warnings = plausibilityWarnings({
      baselineDps: observation.dps,
      setBonuses,
      rows: ranked.map((i) => ({
        itemId: i.itemId,
        name: i.name,
        slot: i.slot,
        deltaDps: i.deltaDps,
        ...(i.owned === true ? { owned: true } : {}),
      })),
      wornSetCounts: setCounts(equipment),
      ...(wornUnrankable.length > 0 ? { wornUnrankable } : {}),
    });

    const rankingBase = {
      contentHash,
      cutoff,
      fight: resolved,
      baseline: {
        dps: observation.dps,
        stdev: observation.stdev,
        metaAdjusted,
      },
      assumptions: {
        maxPhase: input.maxPhase,
        seeds,
        iterations,
        race,
        presetId: presetIdFor(input.spec),
        standing: buildStandingAssumptions(race),
      },
      caps,
      substitutions: [
        ...substitutionsFromMetaRepair(metaSwaps),
        ...metaPreferenceDisclosure(gems.spec),
        ...offHandBlockedDisclosure(blockedOffHand.length),
        ...oneHandBlockedDisclosure(blockedOneHand.length),
        ...candidateSkips.map(candidateSkipSubstitution),
        ...packageSimSkips.map((s) => ({
          field: `${s.setName} ${s.threshold}-piece set bonus`,
          detail: `The ${s.setName} ${s.threshold}-piece set bonus was not measured, because ${s.reason}`,
        })),
      ],
      items: ranked,
      ...(setBonuses.length > 0 ? { setBonuses } : {}),
      ...(warnings.length > 0 ? { plausibilityWarnings: warnings } : {}),
    };

    if (aborted) {
      // No ranking-cache row for a partial run (candidate-pool.md §5.1.4) —
      // the type only permits `complete: true` there, so this branch is the
      // enforcement, not a convention a future edit could quietly drop.
      // Per-sim rows already landed via `cacheSimResult` inside
      // `runCandidate`, so a re-run still resumes cheaply.
      const partial: PartialRanking = { ...rankingBase, complete: false };
      await deps.store.job.update(job.id, {
        status: "done",
        result: partial,
      });
      return partial;
    }

    const ranking: Ranking = { ...rankingBase, complete: true };
    await deps.store.put(rankingCacheKey(contentHash), ranking);
    await deps.store.job.update(job.id, {
      status: "done",
      result: ranking,
    });
    return ranking;
  }

  /**
   * PLAN.md §10 Stage 2, with the method's rationale in `se.ts`.
   *
   * Three constraints that are easy to break and silent when broken:
   *
   * - Each seed's baseline and candidate must share that seed; pairing across
   *   seeds folds baseline wobble into the spread.
   * - `deltaDps` becomes the replicated mean, because that is what this SE
   *   describes. The caller re-sorts afterwards.
   * - The top N comes from above-cutoff rows, not a positional slice, so the
   *   5× budget goes to the shortlist rather than to rows the cutoff hides.
   */
  async function replicateTopItems(
    ranked: RankedItem[],
    winningRequests: ReadonlyMap<number, RaidSimRequest>,
    baselineDps: number
  ): Promise<void> {
    // Screened and unsimmed rows are excluded before the slice, not caught by
    // the throw below: neither was ever simmed at full iterations, so neither
    // has a `winningRequests` entry to re-sim, and both sit in `ranked` with
    // `belowCutoff` false (ticket 156). Selecting on `!belowCutoff` alone let
    // the slice run past a short promoted set into them and throw on a row
    // that was never a replication candidate in the first place.
    const top = usesPairedReplication(seeds)
      ? ranked
          .filter((item) => !item.belowCutoff && item.simmed !== false)
          .slice(0, PAIRED_REPLICATE_TOP_N)
      : [];
    // The total sent so far budgeted re-sims for up to top-N rows; only now is
    // the number of rows known, so the total is restated as the sims done
    // plus the sims this function will run (ticket 566).
    totalSimsForProgress =
      simsDone + (top.length === 0 ? 0 : (seeds.length - 1) * (1 + top.length));
    onProgress?.({
      stage: "simming",
      done: simsDone,
      total: totalSimsForProgress,
    });
    if (top.length === 0) return;
    // Baseline once per seed, shared by every replicated candidate under that
    // seed — the pairing, and also what keeps this 5×(8+1) sims rather than
    // 5×8 baselines on top.
    const baselineBySeed = new Map<number, number>();
    for (const s of seeds) {
      baselineBySeed.set(s, (await simFor(request, s)).dps);
      bumpProgress(s);
    }

    for (const item of top) {
      const candReq = winningRequests.get(item.itemId);
      // A ranked row always has a winning request; a missing one would mean
      // `ranked` and `winningRequests` fell out of step, which is our bug and
      // not something to paper over with an `independent` SE that reads as a
      // deliberate choice.
      if (!candReq) {
        throw new RankError(
          "internal",
          `no recorded request for ranked item ${item.itemId} (${item.name}); ` +
            `paired replication cannot re-sim it`
        );
      }
      const deltas: number[] = [];
      for (const s of seeds) {
        const obs = await simFor(candReq, s);
        deltas.push(obs.dps - baselineBySeed.get(s)!);
        bumpProgress(s);
      }
      item.se = pairedReplicateSe(deltas);
      item.seMethod = "paired-replicate";
      item.deltaDps = deltas.reduce((sum, d) => sum + d, 0) / deltas.length;
      item.deltaPct =
        baselineDps === 0 ? 0 : (item.deltaDps / baselineDps) * 100;
      // Re-evaluated against the mean rather than left at the first seed's
      // verdict: a row whose replicated estimate crosses the cutoff must not
      // keep a `belowCutoff` computed from a number no longer reported.
      item.belowCutoff = !meetsCutoff(item.deltaDps, cutoff);
    }
  }

  /**
   * The first seed's re-runs are cache hits the candidate loop already counted,
   * so only the additional seeds advance the bar — otherwise `done` overshoots
   * the `total` computed from `seeds.length - 1`.
   */
  function bumpProgress(seedForRun: number): void {
    if (seedForRun === seeds[0]) return;
    simsDone += 1;
    onProgress?.({
      stage: "simming",
      done: simsDone,
      total: totalSimsForProgress,
    });
  }

  /** One sim at one seed, through the same cache-then-run path as the loop. */
  async function simFor(
    req: RaidSimRequest,
    seedForRun: number
  ): Promise<SimObservation> {
    const opts = { seed: seedForRun, iterations };
    const cached = await readCachedSim(deps, req, simVersion, opts);
    if (cached) return cached;
    let obs: SimObservation;
    try {
      obs = await deps.sim.run(req, opts);
    } catch (err) {
      throw new RankError(
        "sim-failed",
        err instanceof Error ? err.message : String(err)
      );
    }
    await cacheSimResult(deps, req, simVersion, opts, obs);
    return obs;
  }
}

/**
 * Completion-package synergy (spec §2.2/§2.3): for every set with at least
 * one candidate present in this run's pool, and every threshold above the
 * pieces currently worn, build the completion package, sim it once through
 * the shared cache, and record `SetBonusValue`. Cost target §2.4: at most
 * ~4 extra sims per run — bounded by only building for sets with candidate
 * presence and skipping `not-implemented-in-sim` thresholds entirely.
 */
async function buildSetBonuses(
  deps: Deps,
  candidates: readonly PoolEntry[],
  equipment: readonly SimItemSpec[],
  gems: GemContext,
  race: Race,
  input: RankInput,
  /**
   * `rankUpgrades`'s own compose helper, passed in rather than rebuilt here:
   * a second copy drifts silently, since no test covers both call sites
   * (ticket 212 review). Every composed request must carry the database its
   * own equipment needs.
   */
  composeFor: (equipment: readonly SimItemSpec[]) => RaidSimRequest,
  individualDeltasByItemId: ReadonlyMap<number, IndividualDelta>,
  baseline: DpsSample,
  simVersion: string,
  runOpts: SimRunOpts,
  packageSimSkips: {
    setId: number;
    setName: string;
    threshold: SetThreshold;
    reason: string;
  }[]
): Promise<SetBonusValue[]> {
  // Which sets actually have a pool candidate this run — §2.4's "do not build
  // packages for sets with no candidate presence".
  const setIdsWithCandidates = new Set<number>();
  for (const entry of candidates) {
    const setId = getItem(entry.itemId)?.setId;
    if (setId != null) setIdsWithCandidates.add(setId);
  }
  if (setIdsWithCandidates.size === 0) return [];

  const wornCounts = setCounts(equipment);
  const slotIndexForPoolEntry = (entry: PoolEntry): number | undefined => {
    for (const slotName of simSlotsForPoolSlot(
      entry.slot,
      input.spec,
      entry.itemId
    )) {
      const idx = SIM_ORDER.indexOf(slotName);
      if (idx >= 0) return idx;
    }
    return undefined;
  };

  const results: SetBonusValue[] = [];
  for (const setId of setIdsWithCandidates) {
    const piecesWorn = wornCounts.get(setId) ?? 0;
    const label = setLabel(
      equipment,
      setId,
      candidates.map((entry) => entry.itemId)
    );
    let twoPieceBonus: number | undefined;
    // Set only when the 2pc row itself came back `unmeasurable-at-this-worn-
    // count` (ticket 119 anomaly B) — the specific case where `twoPieceBonus`
    // stays undefined not because no 2pc exists, but because it could not be
    // measured from here. Distinguishing this from "no 2pc bonus" (e.g.
    // not-implemented-in-sim) is the whole point: only this case means the
    // 4pc figure below is missing a real, non-zero term (ticket 127).
    let twoPieceUnmeasurableAtThisWornCount = false;

    for (const threshold of SET_THRESHOLDS) {
      if (threshold <= piecesWorn) continue;

      if (!isBonusImplemented(setId, threshold)) {
        // §2.3: never burn a sim measuring a bonus known to be absent.
        results.push({
          setId,
          setName: label,
          threshold,
          piecesWorn,
          packageItemIds: [],
          packageDeltaDps: 0,
          unmeasured: "not-implemented-in-sim",
        });
        continue;
      }

      const selection = selectPackage(
        setId,
        threshold,
        equipment,
        candidates,
        [...individualDeltasByItemId.values()],
        slotIndexForPoolEntry
      );
      if (!selection.ok) {
        results.push({
          setId,
          setName: label,
          threshold,
          piecesWorn,
          packageItemIds: [],
          packageDeltaDps: 0,
          unmeasured: "insufficient-pieces",
        });
        continue;
      }

      const addedPieces = selection.addedPieces;
      // One added piece means the "package" is that piece's own single swap:
      // identical equipment, so packageDelta − Σ singles is 0 by construction
      // and the real bonus is buried inside the single's delta where this
      // method cannot reach it. Reporting that 0 with an SE printed it as a
      // measurement (ticket 119 anomaly B); say it is unmeasurable instead,
      // and spend no sim. The completing piece is still named so a renderer
      // can say which item would finish the threshold.
      if (addedPieces.length === 1) {
        if (threshold === 2) twoPieceUnmeasurableAtThisWornCount = true;
        results.push({
          setId,
          setName: label,
          threshold,
          piecesWorn,
          packageItemIds: addedPieces.map((p) => p.itemId),
          packageDeltaDps: 0,
          unmeasured: "unmeasurable-at-this-worn-count",
        });
        continue;
      }
      // Applied sequentially, one slot at a time, through the same helper
      // every single-candidate swap uses — spec §2.2 step 1's byte-identical
      // gem/enchant policy.
      let packageEquipment: SimItemSpec[] = [...equipment];
      // Accumulated across pieces, not per piece: the reader is being offered
      // the whole package, so the disclosure is every adjustment the package
      // cost. A later piece can re-swap a socket an earlier one touched, so
      // this is the sequence of swaps that happened, not a set.
      const packageRepairSwaps: MetaRepairSwap[] = [];
      try {
        for (const piece of addedPieces) {
          const outcome = candidateSwapWithRepairs(
            packageEquipment,
            piece.slotIndex,
            piece.itemId,
            gems
          );
          packageEquipment = outcome.equipment;
          // Swaps landing on a slot the package itself fills are the offer,
          // not an adjustment to gear the player keeps — the same exclusion
          // `candidateSwapWithRepairs` already applies to the swapped slot.
          const packageSlots = new Set(addedPieces.map((p) => p.slotIndex));
          packageRepairSwaps.push(
            ...outcome.swaps.filter((s) => !packageSlots.has(s.itemIndex))
          );
        }
      } catch (err) {
        // Same reasoning as the single-candidate loop above: a repair
        // failure on this package's gems must skip only this threshold row,
        // not the rest of the set-value pass or the ranking as a whole.
        if (!(err instanceof MetaRepairError)) throw err;
        packageSimSkips.push({
          setId,
          setName: label,
          threshold,
          reason: `no gem swap could turn your meta gem on.\n${err.message}`,
        });
        results.push({
          setId,
          setName: label,
          threshold,
          piecesWorn,
          packageItemIds: addedPieces.map((p) => p.itemId),
          packageDeltaDps: 0,
          unmeasured: "repair-failed",
        });
        continue;
      }
      const packageRequest = composeFor(packageEquipment);

      let packageObs = await readCachedSim(
        deps,
        packageRequest,
        simVersion,
        runOpts
      );
      if (!packageObs) {
        try {
          packageObs = await deps.sim.run(packageRequest, runOpts);
        } catch (err) {
          packageSimSkips.push({
            setId,
            setName: label,
            threshold,
            reason: `its sim failed.\n${
              err instanceof Error ? err.message : String(err)
            }`,
          });
          results.push({
            setId,
            setName: label,
            threshold,
            piecesWorn,
            packageItemIds: addedPieces.map((p) => p.itemId),
            packageDeltaDps: 0,
            unmeasured: "sim-failed",
          });
          continue;
        }
        await cacheSimResult(
          deps,
          packageRequest,
          simVersion,
          runOpts,
          packageObs
        );
      }

      const addedPieceSamples = addedPieces.map((p) => {
        const individual = individualDeltasByItemId.get(p.itemId);
        return {
          deltaDps: individual?.deltaDps ?? 0,
          se: individual?.se ?? 0,
        };
      });
      const packageSample: DpsSample = {
        dps: packageObs.dps,
        se: packageObs.stdev / Math.sqrt(runOpts.iterations),
      };
      const synergy = computeSynergy({
        baseline,
        packageSample,
        addedPieceSamples,
        ...(threshold === 4 && twoPieceBonus !== undefined
          ? { twoPieceBonus }
          : {}),
      });
      if (threshold === 2) twoPieceBonus = synergy.bonusDps;

      const breaks = brokenSetBonuses(equipment, addedPieces, setId);
      // The 2pc term is missing from this 4pc figure exactly when the 2pc row
      // was `unmeasurable-at-this-worn-count` for the *same* set — not merely
      // whenever `twoPieceBonus` is undefined, which is also true (correctly,
      // with nothing missing) for `not-implemented-in-sim`.
      const selfConfound: SelfSetConfound | undefined =
        threshold === 4 && twoPieceUnmeasurableAtThisWornCount
          ? { threshold: 2 }
          : undefined;
      results.push({
        setId,
        setName: label,
        threshold,
        piecesWorn,
        packageItemIds: addedPieces.map((p) => p.itemId),
        packageDeltaDps: synergy.packageDeltaDps,
        bonusDps: synergy.bonusDps,
        se: synergy.se,
        ...(breaks.length > 0 ? { breaks } : {}),
        ...(selfConfound ? { selfConfound } : {}),
        ...(packageRepairSwaps.length > 0
          ? {
              gemSubstitutions: packageRepairSwaps.map((s) => ({
                itemId: s.itemId,
                // Carried, not dropped: the same item id can legally sit in
                // two slots (paired rings/trinkets), so counting distinct
                // items by id alone collapses two worn rings into one and
                // under-reports the disclosure. `MetaRepairSwap.itemIndex`
                // exists for exactly this (round-4 review, A2).
                itemIndex: s.itemIndex,
                socketIndex: s.socketIndex,
                from: s.from,
                to: s.to,
              })),
            }
          : {}),
      });
    }
  }
  return results;
}

/**
 * The completion packages a member row holds (ticket 118, owner decision
 * 2026-08-11). A row is a member when its item id appears in any of its set's
 * measured packages. A member holds EVERY measured threshold's package for
 * the set, smallest threshold first — both the 2pc and the 4pc figure reach
 * the row as data. The old rule kept only the largest threshold's package, so
 * on the ret artifact every Lightbringer row carried the negative 4pc figure
 * (-6.83) while the positive 2pc figure (+11.31) reached no row at all.
 *
 * Exported for direct testing against the committed report artifacts.
 */
export function memberPackages(
  itemId: number,
  bonusesForSet: readonly SetBonusValue[]
): SetPackageContext[] | undefined {
  const measured = bonusesForSet.filter((b) => b.unmeasured === undefined);
  if (!measured.some((b) => b.packageItemIds.includes(itemId))) {
    return undefined;
  }
  return measured
    .slice()
    .sort((a, b) => a.threshold - b.threshold)
    .map((b) => ({
      threshold: b.threshold,
      deltaDps: b.packageDeltaDps,
      itemIds: b.packageItemIds,
      piecesNeeded: b.packageItemIds.length,
    }));
}

/**
 * Populate `RankedItem.setContext` for every candidate whose item belongs to
 * a set with any attempted `SetBonusValue` (spec §3) — including the
 * crossing case, so a renderer can say "completes 2pc (included in delta)".
 */
function applySetContext(
  ranked: RankedItem[],
  setBonuses: readonly SetBonusValue[],
  equipment: readonly SimItemSpec[]
): void {
  const wornCounts = setCounts(equipment);
  const bonusesBySet = new Map<number, SetBonusValue[]>();
  for (const b of setBonuses) {
    const list = bonusesBySet.get(b.setId) ?? [];
    list.push(b);
    bonusesBySet.set(b.setId, list);
  }

  for (const item of ranked) {
    const setId = getItem(item.itemId)?.setId;
    if (setId == null) continue;
    const bonusesForSet = bonusesBySet.get(setId);
    if (!bonusesForSet) continue;

    const piecesWornBefore = wornCounts.get(setId) ?? 0;
    // The candidate's own item joins the set on this swap: worn count + 1,
    // unless it was already worn (then the count is unchanged).
    const piecesAfterSwap = item.owned
      ? piecesWornBefore
      : piecesWornBefore + 1;
    // Whether *this swap* crosses a threshold is judged against the nearest
    // measurable threshold from *before* the swap — that is the bonus the
    // swap could newly deliver. `nextThreshold` recorded on the context is
    // the forward-looking one from *after* the swap (spec §2.3/§3, finding
    // 3): the smallest implemented threshold still ahead, for a "needs N
    // more" prompt. The two are deliberately evaluated from different counts.
    const thresholdBeforeSwap = nextMeasurableThreshold(
      setId,
      piecesWornBefore
    );
    const crossesThreshold =
      thresholdBeforeSwap !== null && piecesAfterSwap >= thresholdBeforeSwap;
    const nextThreshold = nextMeasurableThreshold(setId, piecesAfterSwap);

    const setContext: SetContext = {
      setId,
      // The set's SetBonusValue rows already resolved this name against the
      // package pieces, which is the only place it is findable for a set the
      // player wears none of. Recomputing from worn gear alone regresses to
      // the bare `set <id>` fallback.
      setName:
        bonusesForSet[0]?.setName ?? setLabel(equipment, setId, [item.itemId]),
      piecesWornBefore,
      piecesAfterSwap,
      nextThreshold,
      crossesThreshold,
    };
    // A swap that leaves the piece count where it found it (re-equipping an
    // item already worn) advances nothing toward `nextThreshold`, so it has no
    // prospective bonus to offer even though its set does — ticket 95.
    const advancesPieceCount = piecesAfterSwap > piecesWornBefore;
    if (advancesPieceCount && !crossesThreshold && nextThreshold !== null) {
      const matching = bonusesForSet.find((b) => b.threshold === nextThreshold);
      if (matching?.bonusDps !== undefined) {
        setContext.prospectiveBonusDps = matching.bonusDps;
        if (matching.breaks && matching.breaks.length > 0) {
          setContext.prospectiveBonusBreaks = matching.breaks;
        }
      }
    }
    // Package membership is independent of everything above: it asks only
    // "is this item one of the pieces a measured package assembles", so it
    // reaches rows whose `nextThreshold` points elsewhere. Every measured
    // threshold's figure rides along (ticket 118) — see `memberPackages`.
    const pkgs = memberPackages(item.itemId, bonusesForSet);
    if (pkgs) setContext.packages = pkgs;
    item.setContext = setContext;
  }
}

/**
 * Which fight answers this run (PLAN.md §5.2, §10 fallback route).
 *
 * Ranked kills win when there are any: a ranked parse is a fight the character
 * was measured on, so it is the better sample of how they play. Only when
 * there is no ranked kill does the run fall through to a `report-events`
 * summary — gear read by walking a report's fights, which is how a character
 * who has never ranked gets an answer at all instead of
 * `RankError('no-qualifying-fight')`.
 *
 * That fallback is not hypothetical. `slamaltman` has ten kills on the SSC
 * encounters and **zero** `encounterRankings` entries, verified 2026-08-05
 * against the live API; the same query returns 19 ranks for a leaderboard
 * character, so the empty result is this character rather than a broken query.
 * Re-check with `.scratch/` probes recorded in docs/verification-log.md.
 *
 * An explicit `RankInput.fight` overrides both — a caller naming a fight has
 * already made this choice — and its route is reported as whatever the summary
 * list says about that fight, or `report-events` when the list does not
 * describe it. Exported for direct unit testing: the preference order is the
 * whole behaviour, and it is invisible from a `Ranking` that only ever holds
 * the winner.
 */
export function resolveFight(
  fights: readonly FightSummary[],
  requested?: FightRef
): ResolvedFight | undefined {
  if (requested) {
    const match = fights.find(
      (f) =>
        f.reportCode === requested.reportCode && f.fightId === requested.fightId
    );
    return match
      ? summaryToResolved(match)
      : {
          ...requested,
          // A caller-named fight the summary list does not describe was not
          // reached through a ranking, so calling it `ranked` would overstate
          // what we know about it.
          route: "report-events",
        };
  }
  const ranked = fights.find((f) => f.route === "ranked");
  const chosen = ranked ?? fights[0];
  return chosen ? summaryToResolved(chosen) : undefined;
}

function summaryToResolved(f: FightSummary): ResolvedFight {
  return {
    reportCode: f.reportCode,
    fightId: f.fightId,
    ...(f.encounterName ? { encounterName: f.encounterName } : {}),
    ...(f.killedAt ? { killedAt: f.killedAt } : {}),
    route: f.route,
    confidence: f.confidence,
    ...(f.salvationUptime === undefined
      ? {}
      : { salvationUptime: f.salvationUptime }),
  };
}

/** Namespaced so a ranking blob cannot collide with another content-addressed value. */
function rankingCacheKey(contentHash: string): string {
  return `ranking:${contentHash}`;
}

/**
 * PLAN.md §11: a sim result for a given request + version can never change.
 * simCacheKey already folds in seed and iterations, so two runs that differ
 * only in which candidates they consider share every request they have in
 * common — which is what makes a partial re-run cheap.
 */
async function readCachedSim(
  deps: Deps,
  req: RaidSimRequest,
  simVersion: string,
  opts: SimRunOpts
): Promise<SimObservation | undefined> {
  return asInternal(() =>
    deps.store.get<SimObservation>(simStoreKey(req, simVersion, opts))
  );
}

/** Namespaced, and built in one place so the read and the write cannot drift. */
function simStoreKey(
  req: RaidSimRequest,
  simVersion: string,
  opts: SimRunOpts
): string {
  return `sim:${simCacheKey(req, simVersion, opts)}`;
}

/**
 * Split from the read so the caller can keep `deps.sim.run` inside its
 * sim-failed catch while this stays outside it: a failing store write is an
 * `internal` fault, and reporting it as `sim-failed` sends an operator to the
 * wrong subsystem.
 */
async function cacheSimResult(
  deps: Deps,
  req: RaidSimRequest,
  simVersion: string,
  opts: SimRunOpts,
  observation: SimObservation
): Promise<void> {
  await asInternal(() =>
    deps.store.put(simStoreKey(req, simVersion, opts), observation)
  );
}

/**
 * The store is ours, not the character's, the log's or the sim's, so its
 * failures carry the one kind that says so. Without this they escape as bare
 * `Error`s, miss the CLI's `instanceof RankError` branch (`cli.ts`), and print
 * a stack trace where an operator expects `internal: …` — which is why the
 * kind was declared but never constructed.
 */
async function asInternal<T>(op: () => Promise<T>): Promise<T> {
  try {
    return await op();
  } catch (err) {
    throw new RankError(
      "internal",
      err instanceof Error ? err.message : String(err)
    );
  }
}

function raceFromSkeleton(skeleton: RaidSimRequest): Race {
  const raw = (
    skeleton as {
      raid?: { parties?: Array<{ players?: Array<{ race?: string }> }> };
    }
  ).raid?.parties?.[0]?.players?.[0]?.race;
  if (raw && isRace(raw)) return raw;
  return "RaceHuman";
}

/**
 * `compose` copies race/name/equipment onto the skeleton's player slot but
 * leaves `talentsString` untouched (compose.ts), so the composed request
 * still holds whatever the pinned preset skeleton set — this reads that
 * same field back out for `capStateFrom` (carry-forward 33).
 */
function talentsStringFromRequest(request: RaidSimRequest): string | undefined {
  const raw = (
    request as {
      raid?: {
        parties?: Array<{ players?: Array<{ talentsString?: string }> }>;
      };
    }
  ).raid?.parties?.[0]?.players?.[0]?.talentsString;
  return typeof raw === "string" ? raw : undefined;
}

function isRace(value: string): value is Race {
  return (
    value === "RaceHuman" ||
    value === "RaceDwarf" ||
    value === "RaceNightElf" ||
    value === "RaceGnome" ||
    value === "RaceDraenei" ||
    value === "RaceOrc" ||
    value === "RaceUndead" ||
    value === "RaceTauren" ||
    value === "RaceTroll" ||
    value === "RaceBloodElf"
  );
}

/**
 * Exported for tests: they must exercise *this* function rather than a copy.
 * A hand-duplicated swap path in the test file silently dropped the
 * `fillOptsForSwap` argument and hid the whole unique/meta gem feature from
 * the suite — see `.scratch/carry-forward/issues/22-…`.
 */
export function equipmentForCandidateSwap(
  equipment: readonly SimItemSpec[],
  slotIndex: number,
  itemId: number,
  gems: GemContext
): SimItemSpec[] {
  return candidateSwapWithRepairs(equipment, slotIndex, itemId, gems).equipment;
}

/**
 * The swap plus the gem swaps meta repair had to make on *other* worn items
 * to activate the candidate's meta.
 *
 * Those swaps are the disclosure PLAN.md §9 policy item 5 requires and
 * ticket 107 found missing: pricing a helm "given four changes to two other
 * items" without saying so misreports what the player is being offered.
 * `equipmentForCandidateSwap` discarded them, so only the *baseline* repair
 * ever reached the report.
 */
export function candidateSwapWithRepairs(
  equipment: readonly SimItemSpec[],
  slotIndex: number,
  itemId: number,
  gems: GemContext
): {
  equipment: SimItemSpec[];
  swaps: readonly MetaRepairSwap[];
  removed: readonly { slotIndex: number; itemId: number }[];
} {
  // Before the swap, and `swapItemAt` takes the cleared array: `swapItemAt`
  // computes `fillOptsForSwap` from whatever array it is handed, so clearing
  // afterwards would leave a unique gem on the removed off-hand item still
  // counted in `usedUnique` and still blocking the candidate's own socket.
  // Guarded by `two-hander-clears-offhand.test.ts` T5 (ticket 370), which
  // goes red on either way of breaking this: reversing the two statements,
  // or passing `equipment` below where `cleared` belongs (ticket 374
  // measured both).
  const { equipment: cleared, removed } = clearOffHandForTwoHander(
    equipment,
    slotIndex,
    itemId
  );
  const swapped = swapItemAt(cleared, slotIndex, itemId, gems);
  const socketed: SocketedItem[] = swapped.map((spec) => ({
    itemId: spec.id ?? 0,
    gems: [...spec.gems],
  }));
  // MetaRepairError propagates as-is rather than wrapping into RankError
  // here: a repair failure on one candidate must skip only that candidate
  // (both callers below catch it for exactly that), not abort the whole
  // ranking the way a baseline-gear repair failure legitimately does.
  const minimized = repairAndMinimize({
    items: socketed,
    epWeights: gems.weights,
    palette: gems.fillPalette,
  });
  return {
    equipment: applyRepairedGems(swapped, minimized.items),
    // The swapped-in candidate's own sockets are the offer itself, not an
    // adjustment to gear the player already had on.
    swaps: minimized.swaps.filter((s) => s.itemIndex !== slotIndex),
    removed,
  };
}

/**
 * Takes the worn off-hand item off when a two-handed candidate fills the
 * main hand, and names what it took (ticket 350).
 *
 * A two-hander occupies both hands, so pricing one beside a worn off-hand item
 * composes gear the game cannot equip. Clearing the slot leaves a legal,
 * ordinary two-hander build and an honest swap — the row then debits the
 * off-hand item's stats through `statDeltaBetween` and discloses it through
 * `RankedItem.removedItems`, so a reader cannot mistake the two-item change
 * for a one-item one.
 *
 * This is a different case from the `offhand` guard in the candidate loop,
 * which covers a two-hander already WORN with a one-hander offered for the off
 * hand. That trade is rejected there because displacing the worn two-hander
 * would price a one-hander while silently costing a two-hander; this one is
 * disclosed rather than rejected because the resulting build is legal and the
 * cost is stated. See that guard's own scope paragraph.
 *
 * Returns the input array untouched, with no removals, in every other case.
 */
function clearOffHandForTwoHander(
  equipment: readonly SimItemSpec[],
  slotIndex: number,
  itemId: number
): {
  equipment: readonly SimItemSpec[];
  removed: readonly { slotIndex: number; itemId: number }[];
} {
  if (slotIndex !== SIM_ORDER.indexOf("mainhand")) {
    return { equipment, removed: [] };
  }
  if (getItem(itemId)?.handType !== HandType.HandTypeTwoHand) {
    return { equipment, removed: [] };
  }
  const offHandIndex = SIM_ORDER.indexOf("offhand");
  const wornOffHandId = equipment[offHandIndex]?.id;
  if (!wornOffHandId) return { equipment, removed: [] };

  const cleared = equipment.map((spec, i) =>
    // The bare-slot value `equipmentFromLoggedGear` writes for an empty slot,
    // so a cleared off hand is indistinguishable from one the player never
    // filled — which is what every downstream gem and stat stage already
    // handles.
    i === offHandIndex ? { gems: [] } : spec
  );
  return {
    equipment: cleared,
    removed: [{ slotIndex: offHandIndex, itemId: wornOffHandId }],
  };
}

function swapItemAt(
  equipment: readonly SimItemSpec[],
  slotIndex: number,
  itemId: number,
  gemCtx: GemContext
): SimItemSpec[] {
  return equipment.map((spec, i) => {
    if (i !== slotIndex) return spec;
    const sameItem = spec.id === itemId;
    const gems = sameItem
      ? [...(spec.gems ?? [])]
      : fillEmptyCandidateGems(
          itemId,
          migrateGemsToItem(spec.gems ?? [], spec.id ?? 0, itemId),
          gemCtx.fillPalette,
          gemCtx.weightRecord,
          fillOptsForSwap(equipment, slotIndex, gemCtx.spec)
        );
    const out: SimItemSpec = { id: itemId, gems };
    // Bare worn slot → no enchant on the candidate (do not invent one), and
    // carry one only where the UI would: isEnchantable is slot-level, so on
    // its own it moves a 2H-only enchant onto a one-hander.
    if (spec.enchant && enchantAppliesToItem(spec.enchant, itemId)) {
      out.enchant = spec.enchant;
    }
    return out;
  });
}

/**
 * Fail loud when no meta preference is recorded for the ranked spec: an empty
 * meta socket otherwise looks identical to a palette that simply had no meta
 * gem, and seating another spec's meta would be silently wrong (the outcome
 * step6-meta-choice-spike.md rejected).
 */
function metaPreferenceDisclosure(
  spec: DetectedSpecId | undefined
): Substitution[] {
  const note = missingMetaPreferenceNote(spec);
  return note ? [{ field: "Meta gem for your spec", detail: note }] : [];
}

/**
 * One line for every one-handed weapon the worn two-hander kept out of the
 * run (`oneHandBlockedEntries`).
 */
function oneHandBlockedDisclosure(count: number): Substitution[] {
  if (count === 0) return [];
  return [
    {
      field: "One-handed weapons",
      detail:
        count === 1
          ? "1 one-handed weapon was not ranked, because you wear a two-handed weapon."
          : `${count} one-handed weapons were not ranked, because you wear a two-handed weapon.`,
    },
  ];
}

/** One line for every off-hand item the worn two-hander kept out of the run. */
function offHandBlockedDisclosure(count: number): Substitution[] {
  if (count === 0) return [];
  return [
    {
      field: "Off-hand items",
      detail:
        count === 1
          ? "1 off-hand item was not ranked, because you wear a two-handed weapon."
          : `${count} off-hand items were not ranked, because you wear a two-handed weapon.`,
    },
  ];
}

/** One item in one slot that the run could not price. */
export type CandidateSkip = {
  kind: "sim" | "repair";
  itemId: number;
  name: string;
  slot: SimSlotName;
  reason: string;
};

/**
 * A ring, trinket or one-hander is tried once per slot, so a failed try says
 * only "this slot" and carries the slot as data for the reader to name: the
 * same item can still rank from its other slot.
 */
export function candidateSkipSubstitution(skip: CandidateSkip): Substitution {
  return {
    field: skip.name,
    slot: skip.slot,
    detail:
      (skip.kind === "sim"
        ? "This item was not ranked in this slot, because its sim failed."
        : "This item was not ranked in this slot, because no gem swap could turn your meta gem on with it equipped.") +
      `\nitem ${skip.itemId}, slot ${skip.slot}: ${skip.reason}`,
  };
}

function fillOptsForSwap(
  equipment: readonly SimItemSpec[],
  slotIndex: number,
  spec: DetectedSpecId | undefined
): FillEmptyOpts {
  const usedUnique = new Set<number>();
  const otherGemIds: number[] = [];
  for (let i = 0; i < equipment.length; i++) {
    if (i === slotIndex) continue;
    for (const id of equipment[i]?.gems ?? []) {
      if (!(id > 0)) continue;
      otherGemIds.push(id);
      if (getGem(id)?.unique) usedUnique.add(id);
    }
  }
  const wornGems = (equipment[slotIndex]?.gems ?? []).filter((id) => id > 0);
  const metaId = findMetaGemId([...otherGemIds, ...wornGems]);
  return {
    usedUnique,
    ...(metaId !== undefined ? { meta: { metaId, otherGemIds } } : {}),
    ...(spec !== undefined ? { spec } : {}),
  };
}

function applyRepairedGems(
  equipment: readonly SimItemSpec[],
  socketed: SocketedItem[]
): SimItemSpec[] {
  return equipment.map((spec, i) => {
    const repaired = socketed[i];
    if (!repaired || !spec.id) return spec;
    return { ...spec, gems: [...repaired.gems] };
  });
}

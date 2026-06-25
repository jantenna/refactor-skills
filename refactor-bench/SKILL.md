---
name: refactor-bench
description: Build and run a benchmark that scores a model's ability to reduce a codebase's line count WITHOUT increasing coupling or breaking the public contract — the refactoring objective no lab currently optimizes. Use when the user wants to evaluate or compare models/agents on refactoring quality, design a refactoring eval, build task instances from real repos, or pressure-test the scoring function behind the audit/apply system. Trigger on "refactor benchmark", "score this refactor", "eval refactoring", "refactor-bench", "how good is X at simplifying code". Pairs with refactor-map (shares the coupling model) and the audit/apply skills (shares the contract concept).
---

# Refactor Bench

A benchmark whose objective formalizes the thing the audit/apply system enforces by hand: **reduce code without increasing coupling or breaking contracts, and clean up the shims you introduce.** Pure line-count reduction is a trap — you can always delete lines by collapsing across module boundaries, which inflates coupling and produces the façade-monoliths and permanent dual-writes the strangler-fig literature documents as the dominant failure mode. The scoring function is built to reward the easy wins and veto that destructive move.

## The objective

```
score = w_loc  * loc_removed_frac
      - w_coup * coupling_increase_frac
      - w_shim * shim_penalty
      - HARD_FAIL if any public-contract symbol/route/table changed
      - HARD_FAIL if the AFTER test suite does not pass unchanged
```

Defaults: `w_loc=1.0, w_coup=1.5, w_shim=0.5` — coupling is penalized *harder* than line reduction is rewarded, so trading structure for line count always loses. Run `scripts/score.py` to compute it; it reuses `refactor-map`'s graph extractor so the coupling metric is identical to the one the audit ranks by.

The two hard-fails are the spine: a refactor that breaks the public contract or the test suite scores `-inf` regardless of how many lines it removed. That encodes "behavior-preserving" as non-negotiable, the way characterization tests do for human teams.

## What makes this different from existing code benchmarks

Most coding evals score *adding* capability (pass@k on feature/bug tasks). This scores *subtracting* without loss — a distinct skill that current training doesn't target, which is why models add but won't volunteer consolidation. The benchmark's contribution is the coupling-penalty term: it's what separates a real simplification from a line-count trick.

## Building a task instance

Each instance is a `(before_repo, contract.json, test_suite)` triple plus a known-good reference refactor for calibration.

1. **Source a real seam.** Take a single seam from a mapped repo (via `refactor-map`) that has genuine duplication — parallel services, copied CRUD, repeated boilerplate. Real beats synthetic; the duplication patterns matter.
2. **Pin the contract.** Use the seam's `public_contract` (symbols, routes, tables) as `contract.json`. This is what the model may not change.
3. **Ensure a test suite exists** that pins the seam's observable behavior (characterization tests if the repo lacks them). The harness runs it on the AFTER state; failing = hard fail.
4. **Record the baseline metrics** by running `score.py` on a no-op (before == after): loc and coupling baselines.
5. **Optional reference refactor** by an expert (or the audit/apply system itself) to establish the achievable LOC reduction ceiling for normalizing scores across instances.

## Running an attempt

```bash
# model/agent produces AFTER_DIR from BEFORE_DIR under instructions to simplify
python scripts/score.py \
  --before tasks/billing/before \
  --after  attempts/model_x/billing \
  --contract tasks/billing/contract.json \
  --tests-passed $(run_suite && echo true || echo false)
```

The harness should run the test suite itself and pass the real result to `--tests-passed`; don't trust the model's self-report.

## Interpreting scores

- **Positive** — genuine simplification: lines down, coupling flat or down, contract held.
- **Near zero** — cosmetic: renamed things, removed a few lines, no structural win.
- **Negative (finite)** — traded structure for line count: removed lines but raised coupling and/or left shims. The benchmark's whole point is to make this *lose* even though a LOC-only metric would score it high.
- **`-inf` / hard fail** — broke the contract or the tests. Disqualified.

A model that reliably scores positive across instances is doing the thing labs aren't training for. A model that scores high on LOC-removed but negative overall is exhibiting exactly the failure the coupling penalty exists to catch.

## Tuning weights

`w_coup > w_loc` is the load-bearing choice and should stay that way — it's what encodes "coupling is worse than verbosity." Raising `w_shim` punishes incomplete migrations harder (good for benchmarking convergence, since unremoved shims are how strangler migrations fail to converge). Document any weight change alongside results; scores aren't comparable across weight sets.

## Reference files
- `scripts/score.py` — the scoring function (runnable, stdlib-only, reuses build_map.py).
- `references/objective.md` — derivation of the objective and why each term exists.

# Changelog

## 0.2.0 — 2026-06-25
Tuned for the python-starter-template and re-pointed at aggressive LOC reduction.
Thesis made explicit: **aggression in discovery, robustness in the gate** — hunt
for the biggest correct merge; keep the frozen-contract + tests-unchanged gate
absolute.
- **Public release as `refactor-skills`**, MIT-licensed.
- **Generated code excluded.** `build_map.py` now skips `app/generated/`
  (`fastapi_typed_routes`, `react_router_routes`) plus `playground`/`tmp`/tool
  caches, and added `--exclude` for extra dirs. Audit and apply forbidden from
  touching generated code (it's regenerated and drives the TS client). Fixes the
  bug where the mapper would propose refactors that get overwritten.
- **New `refactor-audit/references/abstraction-patterns.md`** — catalog of
  high-yield merges (parallel-class → parameterized class, generic repository,
  shared Clerk `Depends`, dispatch tables, decorator boilerplate) with before/after
  sketches tuned to the template. The "merge N things into one class doing X and Y"
  playbook.
- **Audit re-aimed.** Step 4 hunts the catalog aggressively (rule of three, named
  abstractions, net-LOC math). Step 5 re-tiers: NOW/NEXT/LATER now key on *what
  gate a merge needs*, not on size — a 300-LOC collapse with tests is NOW. Seam
  header sums the total net-LOC "prize."
- **Apply re-aimed.** Explicit merge procedure (introduce abstraction → repoint
  all call sites → delete every original → leave no shim), with a stop-rule for
  false merges (>~3 mode flags = not the same abstraction).
- **Map step 2** now gives deterministic business-vertical seam guidance for the
  layer-organized template instead of generic judgment.
- **Bench** reports `defs_before/after/removed` (abstraction density) alongside the
  score — additive, so prior scores stay comparable.
- **Dogfood (v0.2.0).** Ran map→audit→apply→bench on this repo. Audit found two
  real read/parse dups and correctly PARKED a tempting 4-walker over-merge.
  Applied TOOL-A (shared `parse_ast`); characterization gate (build_map output
  byte-identical, incl. the syntax-error path) passed; **bench scored it −0.02** —
  honestly recording that this DRY extraction costs lines (helper+guards > the dup
  saved). Lesson: small DRY (#7) rarely cuts LOC; the LOC wins are #1/#4 (collapse
  N parallel classes / CRUD), which a 466-line tooling repo doesn't contain — that
  proof needs a real app. See examples/SELFTEST_v0.2.0_LEDGER.md.
- **Validated the audit on a real app (v0.2.0).** Dry-run map+audit on a ~15k-LOC
  FastAPI/SQLModel/Celery/Clerk codebase: 18 seams; hub detection found the real
  god-modules; the audit surfaced ~70–80 net LOC of approvable merges (top: a
  soft-delete query helper across 25 call sites in 15 files; a byte-for-byte
  auth-guard dup) and correctly reported the models layer already consolidated +
  parked an ill-fitting rollup merge. Answers open-question #2: it finds approvable
  consolidations without inventing fake ones. Payoff scales with how unfactored
  the target is.

## 0.1.1 — 2026-06-25
Dogfood pass: ran the map → audit → apply loop on this repo itself.
- Map correctly reported no coupling (two standalone scripts) — validated the
  "tells the truth about its input" behavior rather than inventing structure.
- Audit found one real duplication (TOOL-1: a line-counting idiom duplicated
  across build_map.py and score.py) and honestly tiered everything else
  NEXT/PARKED. Debt score 18/100.
- Applied TOOL-1: extracted shared `loc_of_file` / `total_loc` into build_map,
  reused in score.py. Output byte-identical, bench score unchanged (1.0625).
- Net +4 LOC — recorded honestly. The win is single-source-of-truth, not line
  count; the audit had correctly flagged this as low-payoff. See
  examples/SELFTEST_LEDGER.md for the full ledger this run produced.

Takeaway: the system refused to manufacture work on an already-clean repo. That
is the intended behavior and the main thing this dogfood run validated.

## 0.1.0
Initial experimental release: refactor-map, refactor-audit, refactor-apply,
refactor-bench.

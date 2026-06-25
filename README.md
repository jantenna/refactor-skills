# Refactor Skills

A map-driven, ledger-based system for **aggressively** shrinking codebases
**without** breaking them — four coordinated Claude skills plus a benchmark. Built
to handle the case that defeats one-shot "simplify this": large, cross-linked
repos where the right consolidations are global observations no single file-level
view can make.

The goal is smart, robust LOC reduction: find the *biggest correct* abstraction —
"merge these three classes into one that does X and Y" — not the smallest safe
edit. The operating thesis is **aggression in discovery, robustness in the gate**:
the audit hunts hard for big merges; the apply gate (frozen public contract +
existing tests passing unchanged) is what keeps aggression honest. The two are not
in tension — the gate is exactly what lets you be bold.

> **Status: experimental (v0.2.0). The audit is validated on a real ~15k-LOC
> FastAPI/SQLModel/Celery/Clerk app; apply + bench are dogfooded on this repo
> only.** The mechanical parts (dependency-graph extraction, clustering, the test
> gate, ledger persistence) run unattended and are tested. The judgment parts
> (correcting seam boundaries, filling contracts, approving consolidations) are
> **intentionally human steps**. On a real app the audit surfaced ~70–80 net LOC
> of concrete, approvable merges — and honestly reported that the models layer was
> already consolidated (no fake win) and refused an ill-fitting "parallel" merge.
> On its own clean repo it correctly reports "nothing to do." See
> [Open questions](#open-questions).

## Why this exists

A coding agent optimizes for "make the requested change work," not "reduce
system entropy." Left alone it adds; it won't volunteer consolidation, because
consolidation is a *global* observation (class A here duplicates class B there)
and past ~20k lines no single context window holds the whole system. Human teams
solve this with a known sequence — map the seams, pin behavior with
characterization tests, change one seam at a time behind a frozen interface
(Feathers; Strangler Fig). These skills encode that sequence.

## The four skills

| Skill | Job | Edits code? |
|-------|-----|-------------|
| **refactor-map** | Build a two-tier architecture map: a small top-level seam/coupling graph (`MAP.json`) + per-seam manifests with each seam's public contract. Answers *where can I cut safely* before anything proposes *what to merge*. | No |
| **refactor-audit** | Audit ONE seam against the map; append ranked, report-only consolidation proposals to a persistent `LEDGER.md`, scoped by coupling-derived blast radius. Folds in read-only analyzers as evidence. | No |
| **refactor-apply** | Execute ONE approved ledger item under a frozen public contract, gated on tests passing unchanged; then update the ledger and refresh the map. | Yes (one seam's internals) |
| **refactor-bench** | Score a refactor attempt: reward LOC removed, penalize coupling increase and surviving compatibility shims, hard-fail on any public-contract or test breakage. | No |

The map is **two-tier on purpose**: the seam-to-seam graph stays small enough to
reason over even on a 200k-line repo, while each seam's detail is paged in only
when worked. That's what makes the large-repo case tractable.

The bench is the **novel part**: it formalizes "reduce code without increasing
coupling, and you can't buy a contract break with line count" — an objective no
lab currently optimizes, and the reason models add but won't subtract.

## Workflow

```
refactor-map      → .refactor/MAP.json + .refactor/seams/*.json   (once, then refreshed)
  ↓  (you correct seam names + fill public contracts — judgment step)
refactor-audit    → appends proposals to .refactor/LEDGER.md      (one seam at a time)
  ↓  (you approve items — judgment step)
refactor-apply    → executes one item, test-gated, updates ledger + map
  ↓  (repeat apply per approved item)
refactor-bench    → score the before/after (optional, for eval)
```

`.refactor/` is a committed, living artifact — the equivalent of a migration
roadmap. It makes the work resumable across sessions, which is the only way a
large refactor is tractable.

## Install

Add this repo as a plugin marketplace in Claude Code, then install the skills:

```
/plugin marketplace add jantenna/refactor-skills
/plugin install refactor-skills
```

(Or copy individual `*/SKILL.md` dirs into `.claude/skills/` of a project.)

## Build the packaged `.skill` files

Source dirs are committed; packaged zips are build artifacts (git-ignored):

```
./package.sh        # writes dist/*.skill
```

## Stack assumptions

Tuned for the **python-starter-template** (`iloveitaly/python-starter-template`)
and the default stack it scaffolds — FastAPI / SQLModel / Alembic / Celery
/ Clerk. The tuning shows up as:

- **Cautions** — Alembic history is append-only, SQLModel dual-role classes, table
  ownership, Clerk guard dedup.
- **Generated code is excluded** — `app/generated/` (`fastapi_typed_routes`,
  `react_router_routes`) is regenerated and drives the TS client; the mapper skips
  it and audit/apply may not touch it.
- **Layer-aware seams** — the template is organized by layer (`routes/ commands/
  models/ jobs/`), so the map carves seams *business-vertically* (a feature plus
  all its layers) and treats `configuration/ lib/ helpers/` as infra.
- **Abstraction catalog** — `refactor-audit/references/abstraction-patterns.md`
  names the high-yield merges with before/after sketches against this layout.

The core logic is stack-agnostic; only the cautions, the excluded dirs, and the
catalog examples are specific. On a non-template repo, pass `--exclude` for any
generated dirs and re-label seams by hand.

## Open questions

These are the things to pressure-test in review, not rubber-stamp:

1. **Is `refactor-map/scripts/build_map.py` redundant?** If a target repo already
   encodes seams in its directory layout, or already runs a dependency grapher
   (import-linter, grimp, pydeps) or Sourcegraph, the bundled generator may be
   dead weight — and the audit should consume that tool's output instead. Decide
   per repo before trusting the generator.
2. **Does the audit surface *approvable* consolidations?** The system lives or
   dies here. **Validated (v0.2.0):** on a real ~15k-LOC app the audit found
   concrete, evidence-backed merges (e.g. a soft-delete query helper spanning 25
   call sites across 15 files; a byte-for-byte duplicated auth guard) totalling
   ~70–80 net LOC — and honestly reported the models layer was already
   consolidated rather than inventing a win. Payoff scales with how unfactored the
   target is; re-confirm per repo.
3. **Are the clustering/hub heuristics tuned for real scale?** Validated only on
   synthetic repos (≤55 files). Thresholds (`detect_hubs` ratio, `--min-seam`)
   will likely need tuning on a real codebase.

## Acknowledgements

Tuned for [`iloveitaly/python-starter-template`](https://github.com/iloveitaly/python-starter-template)
— the FastAPI / SQLModel / Alembic / Celery / Clerk stack it scaffolds shaped the
stack cautions, the excluded `generated/` dir, and the abstraction catalog.

## License

MIT — see [LICENSE](LICENSE).

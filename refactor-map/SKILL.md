---
name: refactor-map
description: Build or refresh a two-tier architecture map of a codebase — a seam/coupling graph that identifies where the code can be safely cut (seams), how densely the clusters are coupled, and what each seam's public contract is. This is the prerequisite artifact for any large or cross-linked refactor: it answers "where can I cut safely" before anything proposes "what to merge." Use it whenever the user wants to understand a codebase's structure, find module boundaries, map dependencies, prepare for a large refactor or migration, or scope work on a repo too big to hold in context (~50k+ lines). Trigger on "map this codebase", "what are the seams/boundaries", "dependency graph", "where is this coupled", "prep a refactor on a big repo", or as the automatic first step before refactor-audit on a large project. Tuned for FastAPI / SQLModel / Alembic / Celery / Clerk but works on any stack.
---

# Refactor Map

Produces the architecture map the rest of the refactor system runs against. The map's job is to locate **seams** — places you can cut into the codebase to isolate a part for testing or refactoring without changing it (Feathers' term) — and to quantify **coupling**, so blast radius becomes a derived number instead of a guess. Without this artifact, consolidation proposals are local guesses that ignore cross-linking; with it, every later decision is scoped to a seam and every cross-seam edge is treated as a frozen contract.

This skill is read-only with respect to source. It writes only map artifacts.

## The two-tier representation (why it scales)

A single file-to-file graph blows the context window on a large repo and is useless for ranking. So the map is split:

- **`.refactor/MAP.json`** — top-level, deliberately small. Seams (clusters) and the weighted edges between them. This is the only part that must fit in context for cross-seam reasoning and ranking. It stays small because it's seam-to-seam (tens of nodes), not file-to-file (thousands).
- **`.refactor/seams/<seam>.json`** — one manifest per seam, loaded only when working that seam. Holds the seam's internal files, its public contract (exported symbols, routes, events, queue names, table ownership), and internal cohesion metrics.

This mirrors how an engineer holds the whole system's shape lightly while paging in one module's detail at a time.

## Workflow

### 1. Generate the raw dependency data mechanically

Don't read files to infer structure — extract it. Use `scripts/build_map.py` (bundled) which parses imports and call references into a file-level edge list, then run community detection to cluster files into candidate seams. If the script can't run (unsupported language), fall back to the shell probes in `references/probes.md` and build the edge list by hand from import statements.

```bash
python scripts/build_map.py --root . --out .refactor/
```

The script emits a draft `MAP.json` + per-seam manifests. It is a *draft* — mechanical clustering finds densely-connected file groups, but it doesn't know business boundaries. That's the next step.

### 2. Correct seam boundaries against business meaning

This is the judgment step, and it's the one the research is emphatic about: **carve along business boundaries, not just technical ones.** A purely mechanical cut groups files that import each other; it will happily merge two business domains that happen to share a utility, and it will split one domain across two clusters because they're wired through an event bus. Review the draft seams and:

- Rename clusters to business concepts (`billing`, `orders`, `auth`, `notifications`), not `cluster_3`.
- Move files the mechanical pass misfiled — a file belongs to the seam whose *contract* it serves, not whichever it imports most.
- Flag seams that are actually two domains fused by a shared dependency; note them as split candidates.
- Flag a "god module" that everything imports — it's usually a missing set of seams, and it'll dominate every blast-radius calc until split.

**Starter-template layout (the common case):** the python-starter-template is
organized by *technical layer* — `app/routes/`, `app/commands/`, `app/models/`,
`app/jobs/`, `app/lib/`, `app/configuration/`. Mechanical clustering will fragment
each feature across these dirs or collapse everything onto the shared
`configuration`/`database`/`clerk` hubs. Don't accept that. Reassemble seams
**business-vertically**: a seam is a feature and *all* its layers — e.g. `orders`
= `routes/orders.py` + `commands/order_*.py` + `models/order*.py` +
`jobs/order_*.py`. This is what lets the audit collapse a route→command→model
chain as an *in-seam* merge instead of punting it cross-seam. Treat
`configuration/`, `lib/`, `helpers/`, `factories/` as **infra/shared**, not
domains, and `generated/` as off-limits (the mapper already skips it).
`routes/dependencies/` holds the Clerk/auth guards — the prime dedup target — so
keep it visible.

If an `ARCHITECTURE.md` / `CLAUDE.md` exists, reconcile against it and note where reality has drifted from the intended design — that drift list is itself valuable output.

### 3. Capture each seam's public contract

For each seam manifest, record the *externally observable* surface — this is what later refactors are forbidden to change, so it must be explicit:

- Exported/public symbols other seams import.
- HTTP routes (path, method, `response_model`) for FastAPI seams.
- Events emitted/consumed, Celery queue + task names.
- DB tables the seam *owns* vs. merely reads (ownership matters for who's allowed to migrate them).
- For SQLModel: note each table class and whether it's also used as a request/response schema (dual-role classes can't be freely split).

### 4. Weight the cross-seam edges

Each edge in `MAP.json` carries a weight = number of distinct cross-seam references (imports, calls, event subscriptions). This is the raw material for blast radius: a change inside a seam ripples along its outgoing edges proportional to weight. Heavy edges are the contracts most expensive to break and the cuts most worth making cleaner. Mark any edge that is bidirectional and heavy — that's a fused boundary, the prime candidate for introducing a clean seam (an interface/façade) the way human teams do before strangling.

### 5. Emit the map and a human summary

Write the artifacts under `.refactor/`, then give the user a short summary: seam count, the 3–5 heaviest cross-seam edges (the coupling hot spots), any god modules, any fused boundaries, and drift from the stated architecture. Offer `refactor-audit` scoped to the lowest-coupling seam first (best proof-of-concept: real value, low blast radius — the research's explicit advice for where to start).

## Keeping the map alive

The map is not one-shot. After `refactor-apply` lands a change, the affected seam manifest and any changed edges must be refreshed (apply does this, or re-run `build_map.py --incremental --seam <name>`). A stale map produces wrong blast-radius numbers, which is worse than no map. Treat `.refactor/` as a committed, living artifact — the equivalent of the "living migration roadmap" human teams maintain.

## Reference files

- `scripts/build_map.py` — dependency extraction + community detection → draft map.
- `references/probes.md` — language-agnostic shell probes for when the script can't run.
- `references/schema.md` — exact JSON schema for `MAP.json` and seam manifests (read before hand-editing).

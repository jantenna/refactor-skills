---
name: refactor-audit
description: Audit ONE seam of a mapped codebase and append ranked consolidation proposals to a persistent ledger — report-only, no code changes. Runs against the architecture map produced by refactor-map, so every proposal is scoped to a seam and ranked by coupling-derived blast radius, and every cross-seam edge is treated as a frozen contract. Folds in read-only analyzers (/engineering:code-review, static tools) as evidence. Use whenever the user wants to simplify, de-duplicate, cut down, or find the right abstractions in an existing codebase — especially large or cross-linked ones. Trigger on "simplify this", "what should I merge", "find duplication", "reduce complexity", "tech debt scan", "audit the billing module", or as the step after refactor-map. If no map exists yet on a large repo, run refactor-map first. Tuned for FastAPI / SQLModel / Alembic / Celery / Clerk but works on any stack.
---

# Refactor Audit

Finds the consolidations a coding model won't volunteer, scoped to one seam, and writes them to a ledger for later execution. This is strictly the *find-the-abstraction* job; it never edits, creates, moves, or deletes source. Implementation is `refactor-apply`'s job, one approved ledger item at a time.

The reason this is a separate, report-only step: a coding agent optimizes for "make the requested change work," not "reduce system entropy." Consolidation is a *global* observation, and the global view lives in the map, not in any one file. Audit reads the map, reasons about one seam against its frozen contract, and proposes — it does not act.

## Prerequisites

- An architecture map at `.refactor/MAP.json` + `.refactor/seams/`. If it's missing on a non-trivial repo, run `refactor-map` first — auditing without it produces local guesses that ignore cross-linking. On a small repo (<~5k lines, fits in context) you may skip the map and audit the whole thing at once.
- The ledger at `.refactor/LEDGER.md`. Create it if absent (template below).

## Workflow

### 1. Pick the seam and load only what you need

Read `MAP.json` for the seam list and coupling. Choose the target seam — default to the **lowest-coupling seam not yet audited** (best proof-of-concept: real value, low blast radius), unless the user names one. Load that seam's manifest (`.refactor/seams/<seam>.json`) for its files and public contract. Do **not** load other seams' internals — you reason about them only through edges in MAP.json. This is what keeps the audit tractable on a 200k-line repo: one seam's detail in context, the rest as a coupling summary.

### 2. Freeze the cross-seam contract

From MAP.json, list every edge touching this seam. Each is a **frozen contract** — any proposal that would change a symbol, route, event, or table that another seam depends on is out of bounds for an in-seam consolidation and must instead be logged as a LATER item requiring a seam-interface change (the "introduce a clean seam before cutting" move). Write the frozen list into the audit notes so apply can check against it.

### 3. Gather evidence (read-only analyzers)

Within the seam's files only, run whatever read-only analysis is available and fold results into findings rather than re-deriving by hand:

- `/engineering:code-review` on the seam's heaviest files for correctness/quality signal.
- Static tools if present: `ruff`, `vulture` (dead code), `radon cc` (complexity), `mypy`. Run and capture; don't install new deps.
- Grep-confirm any "unused" claim before trusting it.

These are evidence sources for the proposal — none of them edit code. If `/simplify` or any editing tool is available, do **not** run it here; that's apply's job under test-gating.

### 4. Hunt the patterns aggressively — biggest correct merge first

The objective is **aggressive but robust LOC reduction**: find the *largest correct*
consolidation in the seam, not the smallest safe edit. Aggression is safe here
because audit only proposes — the apply gate (frozen contract + tests unchanged)
is what keeps it honest. So propose boldly; let the gate veto.

Read `references/abstraction-patterns.md` — it's the catalog of high-yield merges
with concrete before/after sketches tuned to the starter template. Hunt against it.
The headline move is **collapsing N parallel things into one class/function that
does X and Y, parameterized by the axis they differ on.** Apply the **rule of
three**: a shape seen 3+ times gets abstracted.

For each finding capture: `file:line` of every occurrence, the **named unifying
abstraction** ("merge A, B, C into `Thing` exposing `x()`, `y()`; callers pass
`<differing axis>`"), estimated **net** LOC removed (count the new abstraction
against the deletions — honest math, not gross), and **blast radius** (stays
in-seam, or touches a frozen edge?). A proposal without a concrete abstraction
name is not done — that naming is the deliverable apply can't generate itself.

Hunt order, highest payoff first:

- **Parallel classes/services → one parameterized class.** Catalog #1. The biggest wins.
- **Near-identical functions differing by a constant/type → generic + arg.** #2. Rampant in the template's `commands/*_export.py`, `*_seed.py`.
- **Copy-pasted Clerk/auth guards → one shared `Depends`** in `routes/dependencies/`. #3. Classic NOW.
- **Duplicated CRUD across models → generic repository/base.** #4. Highest LOC payoff in CRUD-heavy seams.
- **Duplicate schemas / dispatch chains / repeated boilerplate** → #5, #6, #7.
- **Dead code** — unused exports, unreachable branches, endpoints never routed, Celery tasks never enqueued. Confirm with grep; mark low-confidence "verify."
- **Cross-layer vertical collapse** within the seam (#8) — only if seams are business-vertical (they should be; see refactor-map step 2).

Do not propose touching `app/generated/` (regenerated) or squashing Alembic
history (applied state). Over-complexity (functions >30 lines, nesting >3, magic
values) is worth noting but ranks below the merges above — it rarely moves LOC much.

### 5. Tier by what gates the merge, not by timidity, then append to ledger

Don't discount big merges away. Blast radius decides **sequencing and what gate a
merge needs**, not whether to propose it. Tier by the gate, not the size:

- **NOW** — in-seam *and* has tests covering it. Safe to apply now, at any size. A
  300-LOC CRUD collapse with tests is NOW, not NEXT.
- **NEXT** — in-seam but the code isn't tested. The only thing between it and NOW
  is a characterization test; apply writes one first, then proceeds.
- **LATER** — touches a frozen cross-seam edge. Needs a clean interface introduced
  as its own reviewed change before the merge. Real, just not in-seam yet.
- **PARKED** — genuinely not worth it (low net LOC, hurts clarity, over-merge risk).

Sum the **total net LOC removable** across NOW+NEXT and put it in the seam header —
that's the prize, and the whole point is to make it large and real. **Append** to
`.refactor/LEDGER.md` (never overwrite — it's the living record across runs):

```
## <seam> — audited <date> | prize: ~440 net LOC removable (NOW 140 + NEXT 300)
Frozen contract (do not change): <symbols/routes/events/tables other seams depend on>

### NOW
- [ ] BILL-1 | merge InvoiceReconciler+PaymentReconciler into `Reconciler(model,event)` | ~140 net LOC | in-seam | tests: yes
      proposal: <named abstraction: the class, its methods, the differing axis>
      risk: <what to verify — e.g. event names emitted identical>
### NEXT
- [ ] BILL-2 | dedupe CRUD across 4 models into `Repository[T]` | ~300 net LOC | in-seam | tests: NO — characterize first
### LATER
- [ ] BILL-3 | unify charge() shared with orders | ~80 LOC | crosses billing<->orders edge | needs seam interface
### PARKED
- BILL-4 | <finding> — not worth it because <reason>
```

Each item gets a stable ID (`<SEAM>-<n>`) so apply and the bench can reference it. Items already present from a prior run are not duplicated — reconcile against existing IDs.

### 6. Update the map's debt view and stop

Append a one-line debt score for the seam (0 pristine → 100 rewrite territory) to the ledger header. Give the user a short summary: seam audited, NOW count and total LOC removable at low risk, anything forced to LATER by cross-seam coupling. Point them at `refactor-apply <id>` for execution. Do not start implementing.

## Stack cautions

- **Generated code is off-limits**: never propose changes to `app/generated/` (`fastapi_typed_routes`, `react_router_routes`) — it's regenerated from source and drives the TS client. The mapper skips it; the audit must too.
- **Alembic migrations**: never propose deleting/squashing migration history; it's applied state.
- **SQLModel dual-role classes**: check table-vs-schema role before proposing any class merge (it's in the seam manifest's `public_contract`).
- **Clerk guards**: a single shared auth dependency replacing copy-paste is a classic NOW win — verify it preserves the exact unauthorized-response shape.
- **Table ownership**: only the seam that `owns_tables` a table may have a proposal touching its schema; a seam that merely `reads_tables` it cannot.

## Ledger template (create if absent)
```
# Refactor Ledger
Map: .refactor/MAP.json | started <date>
Debt scores: <seam>:NN ...

(audit appends seam sections below)
```

## Reference files

- `references/abstraction-patterns.md` — the catalog of high-yield merges (parallel-class collapse, generic repository, shared dependency, dispatch tables) with before/after sketches tuned to the starter template. Page it in during step 4.

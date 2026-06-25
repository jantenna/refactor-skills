---
name: refactor-apply
description: Execute ONE approved ledger item from a refactor audit, under hard constraints that forbid changing the seam's public contract, gated on characterization/contract tests passing unchanged, then update the ledger and map. Use after refactor-audit (or when the user names a specific approved consolidation) and they say "apply BILL-1", "do that merge", "execute the consolidation". Changes code, but only one seam's internals at a time, never the frozen cross-seam contract, and verifies against a test baseline before declaring success. Do NOT use this to hunt for things to refactor — that's refactor-audit. Tuned for FastAPI / SQLModel / Alembic / Celery / Clerk but works on any stack.
---

# Refactor Apply

Executes a single approved ledger item safely. The whole design is: bold internal change behind an unchanged public contract, proven by tests, recorded in the ledger. One item per invocation — batching consolidations is how a refactor becomes an unreviewable blast.

## The contract: what you may not touch

Non-negotiable. The frozen surface is defined by the seam's `public_contract` in `.refactor/seams/<seam>.json` and the frozen-edge list in the ledger item. You may not:

- Change any exported/public function or method signature in `public_contract.exported_symbols`.
- Change any route's path, method, or `response_model` (FastAPI response bodies/status codes stay byte-identical).
- Edit anything under `app/generated/` (`fastapi_typed_routes`, `react_router_routes`). It's regenerated and drives the TS client; a change there is a contract break, not a refactor.
- Change any event name, Celery queue, or task name other seams depend on.
- Change the schema of any table — **and** you may only touch a table at all if this seam `owns_tables` it. No new Alembic migration unless the ledger item explicitly is a schema change (rare; then the migration is the reviewed deliverable).
- Add new third-party dependencies.
- Change any symbol listed in the ledger item's frozen-contract line.

Allowed (internal only): extract duplicated logic into a shared private helper/class; collapse nested conditionals; remove confirmed-dead code; replace magic values with constants; improve internal names; unify the parallel implementations the ledger item named.

If the item itself requires changing the contract (a LATER "needs seam interface" item), STOP — that's a different, larger operation (introduce the interface as its own reviewed change first).

## Workflow

### 1. Load the one item and its seam

Read the ledger item by ID (e.g. `BILL-1`). Restate it in one line: *"Applying BILL-1: merge `InvoiceReconciler` into `BillingService` — internal to seam `billing`, contract frozen."* Load that seam's manifest for the frozen contract. If the item is vague or actually several changes, do only the first and note the deferral.

### 2. Establish the test baseline FIRST

The gate. Identify the tests covering this seam — prefer the **characterization/contract tests** that pin the seam's externally observable behavior (the cross-seam contract), plus unit tests. Run them, record the result.

```bash
# adapt to the project runner
pytest path/to/seam/tests -q 2>&1 | tail -30
```

- **Green** → proceed.
- **Already red** → stop; report which fail; ask whether to fix first or proceed treating them as pre-existing (don't build on a broken baseline silently).
- **No tests at the seam** → the audit should have tiered this NEXT, not NOW. Offer to write a characterization test pinning current behavior *before* refactoring (capture current outputs for representative inputs, including current quirks — characterization tests document what the code *does*, not what it should). Get agreement; refactoring an untested seam is a leap of faith and must be named as one.

### 3. Make the change — internals only, and finish the merge

Implement the single consolidation, strictly inside the contract. The item may be
*large* — collapsing N parallel classes into one is encouraged — as long as it's
**one concept** and the contract holds. Bold internal change is the point; timid
diffs are the failure mode. The standard merge procedure:

1. **Introduce the unifying abstraction** named in the ledger item (the parameterized class, generic repository, shared `Depends`, dispatch table — see refactor-audit's `abstraction-patterns.md`).
2. **Repoint every call site** to it, keeping observable behavior identical.
3. **Delete all the originals** — every one of the N things being merged. `grep` to confirm zero remaining references before deleting.
4. **Leave no shim.** Don't keep the old names as re-exports "for safety" — an unremoved compatibility shim is an unfinished merge, it's what the bench penalizes, and it's how strangler migrations fail to converge. If a name must survive, it's frozen contract and belongs in the abstraction, not in a forwarding stub.

For FastAPI, route decorators/paths/params/`response_model` are untouched; only
bodies and helpers change. For SQLModel, confirm a class's table-vs-schema role
before collapsing. Keep the diff legible: a reviewer should see "N things became
one" at a glance. If midway you find the N things aren't actually the same
abstraction (the unified signature needs >~3 mode flags), stop and re-tier the
item — a false merge is worse than none.

### 4. Verify against the baseline

Re-run the exact same tests.

```bash
pytest path/to/seam/tests -q 2>&1 | tail -30
```

- **Same green as baseline** → success.
- **Newly red** → do not edit tests to pass. Either fix the implementation so the original tests pass unmodified, or if the contract genuinely can't be preserved, revert and log why. A test needing changes means the public contract moved — that's a stop, not a patch.
- Run lint/type tools if the project uses them; no new violations.

### 5. Record and refresh — then stop

This is what makes the system stateful and resumable:

- Mark the ledger item done: `- [x] BILL-1 ... | applied <date> | net −167 LOC (−214/+47)`.
- Refresh the map for the changed seam so blast-radius numbers stay accurate: `python .refactor/../refactor-map/scripts/build_map.py --root . --out .refactor/` (or incremental if available). A stale map gives wrong numbers, worse than none.
- Summarize: what merged, net line change, confirmation contract unchanged and tests match baseline, the diff for review.

Then stop. Don't roll into the next item — each is a separate approval and invocation.

## Stack cautions

- **Never generate an Alembic migration as a side effect.** If a refactor seems to need a schema change, it's out of scope — flag and stop.
- **Clerk/auth unification**: verify merged dependency preserves the exact unauthorized status code and error body.
- **Celery merges**: parameterized task must enqueue to the same queue(s); confirm routing and serialization unchanged.
- **Response models**: if a schema is shared post-merge, diff a sample serialized response before/after — field names, ordering, optionality identical.

# Abstraction patterns — the high-yield merges

The catalog the audit hunts against. Page this in during audit step 4. The job is
**aggressive but robust** LOC reduction: find the *biggest correct* consolidation,
not the smallest safe edit — then let the apply gate (frozen contract + tests
unchanged) keep it honest. Aggression lives here, in discovery. Robustness lives
in the gate. They are not in tension.

Each pattern below is something a coding agent will not volunteer mid-task,
because spotting it requires holding several files at once and naming an
abstraction that doesn't exist yet. That naming — "these three become one class
that does X and Y" — is the whole deliverable.

## The rule of three

Two occurrences: note it, usually PARK. **Three or more: abstract it.** Three is
the line where a shared abstraction pays for its own indirection. When you see a
shape the third time, the proposal writes itself: name the thing all three are,
and the parameters by which they differ.

State the proposal as: **"merge A, B, C into `Thing` exposing `x()`, `y()`;
callers pass `<the axis they differ on>`."** Concrete names, concrete methods,
concrete differing axis. Vague proposals ("reduce duplication in billing") don't
survive to apply.

---

## 1. Parallel classes/services → one parameterized class  *(highest yield)*

The headline merge. N classes/services with the same method shape doing the same
job for different subjects.

```python
# BEFORE — three services, ~same body, differ by model + event name
class InvoiceReconciler:
    def run(self, id): row = db.get(Invoice, id); ...; emit("invoice.reconciled", id)
class PaymentReconciler:
    def run(self, id): row = db.get(Payment, id); ...; emit("payment.reconciled", id)
class RefundReconciler:
    def run(self, id): row = db.get(Refund, id); ...; emit("refund.reconciled", id)

# AFTER — one class, the differences are data
class Reconciler:
    def __init__(self, model, event): self.model, self.event = model, event
    def run(self, id): row = db.get(self.model, id); ...; emit(self.event, id)

invoice_reconciler = Reconciler(Invoice, "invoice.reconciled")
```

Three classes → one class + three one-line configs. The axis of variation (model,
event) becomes constructor args. Watch: if the bodies have genuinely divergent
branches, that divergence is the real interface — extract a base with one abstract
hook rather than forcing a false merge.

## 2. Near-identical functions differing by a constant/type → generic + arg

```python
# BEFORE
def export_orders_csv(project_id): ...  # 40 lines
def export_invoices_csv(project_id): ... # 40 lines, differs in the query + columns

# AFTER
def export_csv(project_id, *, query, columns): ...   # 42 lines, once
```

Two 40-line funcs that differ in two expressions → one 42-line func. Pull the
differing expressions up as params. In the starter template this is rampant in
`app/commands/*_export.py` and `*_seed.py` — same skeleton per subject.

## 3. Copy-pasted FastAPI dependency / Clerk guard → one shared `Depends`

The template's classic NOW win. Auth/permission checks copy-pasted into route
bodies instead of shared from `app/routes/dependencies/`.

```python
# BEFORE — in N route files
@router.get("/x")
def x(user=Depends(current_user)):
    if not user.is_admin: raise HTTPException(403)   # repeated everywhere
    ...

# AFTER — one dependency in app/routes/dependencies/, used N times
def require_admin(user=Depends(current_user)):
    if not user.is_admin: raise HTTPException(403)
    return user

@router.get("/x")
def x(user=Depends(require_admin)): ...
```

**Robustness:** the merged guard must preserve the *exact* status code and error
body — diff one unauthorized response before/after. The route's `response_model`,
path, and method are frozen contract (they generate the TS client).

## 4. Duplicated CRUD across models → one generic repository/base

```python
# BEFORE — per model: get / list / create / update / delete, identical but typed
# AFTER
class Repository(Generic[T]):
    def __init__(self, model: type[T]): self.model = model
    def get(self, id): ...
    def list(self, **f): ...
    # create/update/delete once

users = Repository(User); orders = Repository(Order)
```

Highest LOC payoff in a CRUD-heavy app. **Caution (SQLModel):** confirm each
class's table-vs-schema role before collapsing — a dual-role class (table *and*
request/response model) can't be freely merged.

## 5. Duplicate Pydantic/SQLModel schemas of identical shape → one

Same fields, two names (`UserOut`, `UserResponse`). Merge to one; repoint
references. **Caution:** if either is a route `response_model`, that name is
frozen contract — keep the name the contract uses, alias or delete the other.

## 6. if/elif (or per-type module) dispatch → a registry/table

```python
# BEFORE
def handle(event):
    if event.type == "a": return handle_a(event)
    elif event.type == "b": return handle_b(event)
    elif event.type == "c": return handle_c(event)   # grows forever

# AFTER
HANDLERS = {"a": handle_a, "b": handle_b, "c": handle_c}
def handle(event): return HANDLERS[event.type](event)
```

Turns an O(n)-line growing conditional into one lookup. Common in webhook/job
routing — see `app/jobs/process_webhook.py`. New types become one dict entry.

## 7. Repeated boilerplate around a resource → a context manager / decorator

Session open/close, try/except/log, timing, retry patterns repeated per function.

```python
# BEFORE: every job repeats setup/teardown/error-log
# AFTER:
@with_session_and_logging
def reconcile(session, id): ...   # the boilerplate lives once
```

Decorators/`contextmanager` collapse cross-cutting boilerplate without raising
coupling — the body shrinks and the shared concern is named once.

## 8. Cross-layer vertical merge within one business seam

The starter template is organized by *layer* (`routes/ commands/ models/ jobs/`),
so one feature is smeared across directories. When a route does nothing but
unwrap a request and call a one-use command that does nothing but call a model
method, that indirection is dead weight — collapse it into the layer that owns
the behavior. This stays *in-seam* only if your map's seams are business-vertical
(feature = its routes + commands + models + jobs). Map them that way; see
refactor-map step 2.

---

## What is NOT a smart reduction (the bench vetoes these)

- **Collapsing across a business boundary to delete lines** — fewer files, higher
  coupling. The `w_coup > w_loc` penalty exists to make this lose.
- **Replacing logic with a shim/re-export** — lines move, don't disappear; the
  shim penalty catches surviving ones.
- **Deleting error handling / edge cases** — lines down, behavior broken; the
  test gate hard-fails it.
- **Over-merging genuinely different things** behind a flag-soup interface (the
  `def f(a, b, mode, kind, legacy=False)` god-function). If the unified signature
  needs >~3 mode flags, they weren't the same abstraction. Stop.

A real merge **reduces both LOC and coupling** (it removes duplicate edges). If a
proposal lowers LOC but raises coupling, it's pattern-from-this-list-done-wrong —
re-examine before laddering it into NOW.

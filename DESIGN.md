# Design notes (ADR-style)

Short rationale for the load-bearing decisions, so review targets the design.

## 0. The thesis: aggression in discovery, robustness in the gate

The objective is *aggressive* LOC reduction — the biggest correct abstraction, not
the smallest safe edit. The risk people associate with aggression (broken behavior,
façade-monoliths) is real, so the design separates the two concerns rather than
trading one off against the other:

- **Discovery is where we're aggressive.** The audit hunts the full abstraction
  catalog, applies the rule of three, and proposes large merges — including
  300-LOC collapses — because proposing costs nothing; it doesn't touch code.
- **The gate is where we're rigorous.** Apply changes one *concept* at a time
  behind a frozen public contract, and the existing tests must pass *unchanged*. A
  test that needs editing means the contract moved — a stop, not a patch.

This is why aggression and safety aren't in tension here: the gate is precisely
what makes boldness affordable. Sections 5 and 6 are that gate; everything else
serves discovery. The blast-radius tiering (§4) sequences and gates merges by the
guarantee they need (tested-and-in-seam vs. needs-characterization vs.
needs-interface) — it never suppresses a merge for being large.

## 1. Why four skills instead of one

The find-the-abstraction job and the implement-it job are different tasks.
Mixing them produces timid, local diffs — the model won't propose a consolidation
while it's busy making a change work. So **audit is report-only and apply is the
only thing that edits**, one approved item at a time. Map and bench are separate
because they're independently useful (a map is worth having without a refactor;
the bench scores anyone's refactor, human or model).

## 2. Why a map, and why two-tier

Consolidation is a global observation; at scale the global view can't live in one
context window. The map externalizes it. It's **two-tier** — a small seam-to-seam
graph that fits in context for ranking, plus per-seam manifests paged in on demand
— because a flat file-to-file graph blows context on a large repo and is useless
for ranking anyway. This mirrors how an engineer holds the system's shape lightly
while paging in one module's detail.

## 3. Why a persistent ledger

A large refactor spans sessions; no context holds it. The `LEDGER.md` is the
living migration roadmap human teams keep — what's done, in progress, parked, and
why. It's append-only and makes the work resumable. Without it, every session
re-derives the plan.

## 4. Why blast-radius ranking, not LOC ranking

A 200-line dedup touching one seam is tractable; the same dedup spanning four
seams is a multi-quarter migration. Ranking by lines-removed alone rewards the
second. Blast radius = coupling-graph reach, so it falls out of the map directly.

## 5. Why the contract is frozen and tests gate apply

Refactoring is *by definition* behavior-preserving. The seam's public contract
(symbols, routes, events, owned tables) is the externally observable surface;
apply may not change it, and the existing tests must pass **unmodified** — a test
needing edits means the contract moved, which is a stop, not a patch. This is the
characterization-test discipline from Feathers, encoded as a gate.

## 6. Why the bench penalizes coupling harder than it rewards LOC

You can always delete lines by collapsing across a boundary — which raises
coupling and produces façade-monoliths / permanent dual-writes (the documented
Strangler failure modes). `w_coup (1.5) > w_loc (1.0)` makes that trade always
lose, and contract/test breakage is `-inf`, not a discount, so line count can't
buy a broken contract. This penalty term is the part no lab optimizes and the
reason the bench exists.

## Known weak points (see README open questions)

- `build_map.py` may be redundant with existing dep tooling or directory layout.
- Heuristics validated only on synthetic repos; thresholds need real tuning.
- Textual contract check is coarse; the test suite is the real backstop.

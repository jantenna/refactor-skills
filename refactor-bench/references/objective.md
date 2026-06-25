# The refactor-bench objective: derivation

## Why not just minimize lines of code?

Because LOC is trivially gameable in the destructive direction. You can delete
lines by:
- collapsing two modules across a business boundary (fewer files, but now every
  change touches both domains — coupling up),
- replacing real logic with a re-export/shim (lines move, don't disappear),
- deleting error handling and edge cases (lines down, behavior broken).

Each of these *improves* a naive LOC metric while making the codebase worse.
The strangler-fig literature names the endpoints of this road: façade-monoliths
(routing layers that accumulated logic) and permanent dual-writes (temporary
sync layers that became load-bearing). So LOC reduction is necessary but
nowhere near sufficient.

## The terms

**`+ w_loc * loc_removed_frac`** — the thing we actually want: less code doing
the same work. Fractional (not absolute) so instances of different sizes are
comparable.

**`- w_coup * coupling_increase_frac`** — the anti-gaming term. Coupling =
total inter-file import/reference edges (same extractor as refactor-map). A
real consolidation holds coupling flat or reduces it (merging duplicates
removes edges); a fake one that collapses across boundaries raises it. Weighted
`1.5 > w_loc=1.0` so no amount of line removal justifies a coupling increase.

**`- w_shim * shim_penalty`** — convergence term. Counts compatibility shims /
adapters / dual-write markers per 100 lines. Migrations fail to converge when
shims survive past usefulness; penalizing them rewards *finishing* the cut, not
just starting it.

**HARD_FAIL on contract change** — behavior preservation, encoded as the public
surface (symbols/routes/tables) staying intact. This is the benchmark analog of
characterization tests: the refactor must not change what the system exposes.

**HARD_FAIL on test failure** — the behavioral baseline. Even if the contract
tokens are textually present, the suite must pass, catching semantic breakage
the textual check misses.

## Why two hard-fails instead of penalties

Because they're categorical, not gradual. A refactor that changes behavior
isn't "a worse refactor" — it's not a refactor at all (refactoring is by
definition behavior-preserving). Making them `-inf` rather than a large penalty
prevents a model from "buying" a contract break with a huge line reduction.

## Known limitations

- **Textual contract check is coarse.** It catches deletion/rename of public
  tokens but not signature changes that keep the name. The test suite is the
  real backstop; invest there.
- **Coupling proxy is import-edge count.** It doesn't weight by call frequency
  or distinguish a leaf dependency from a core one. Good enough to catch
  boundary-collapse; refine with weighted edges if needed.
- **Doesn't reward readability/naming.** Out of scope by design — those aren't
  safely automatable to score, and conflating them dilutes the structural
  signal this bench exists to measure.

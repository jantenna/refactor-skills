# Refactor Ledger
Map: .refactor/MAP.json | started 2026-06-25
Debt scores: tools:18 (low — small, mostly clean; one real dup)

## tools (build_map.py + score.py) — audited 2026-06-25
Note: repo is two standalone scripts with no import coupling between them, so
the map is trivial; audited by hand per skill workflow. score.py already does
`import build_map as bm`, so shared helpers belong in build_map.
Frozen contract (do not change): build_map.py CLI flags (--root/--out/--min-seam)
and JSON output schema; score.py CLI flags and JSON result shape; the public
function names other code/imports rely on (find_py_files, build_graph).

### NOW
- [x] TOOL-1 | applied 2026-06-25 | shared loc_of_file/total_loc in build_map, reused in score.py | output byte-identical, score unchanged (1.0625)
      proposal: add `loc_of_file(path)` + `total_loc(root)` to build_map; have
      build_map.main() and score.total_loc() both call it. Removes the duplicated
      `sum(1 for _ in open(...))` idiom in two places.
      risk: score.total_loc returns (n, files) tuple — preserve that signature
      since main() unpacks it.

### NEXT
- [ ] TOOL-2 | build_map.main() is long (~100 lines) doing extract+cluster+emit;
      could split emit_manifests() / emit_map() helpers | ~0 LOC | readability only
      — deferred, not a dup, no line savings, low payoff.

### PARKED
- TOOL-3 | score.count_shims re-walks files like total_loc — could share the walk,
  but they filter differently (read vs count); merging hurts clarity. Not worth it.

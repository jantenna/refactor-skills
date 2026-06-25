# Refactor Ledger
Map: .refactor/MAP.json | started 2026-06-25
Debt scores: tools:14 (low — small, already-dogfooded repo; two real read/parse dups)

## tools (build_map.py + score.py) — audited 2026-06-25 | prize: ~6 net LOC + 2 single-source-of-truth wins
Note: one seam, two scripts; score.py imports build_map (the one internal edge).
Small enough to audit whole. Re-audit after the v0.2.0 changes added `total_defs`
and a third file-walker to score.py, strengthening the rule-of-three case parked
in v0.1.1 (TOOL-3).
Frozen contract (do not change): build_map CLI flags (--root/--out/--min-seam/--exclude)
+ JSON output schema; score.py CLI flags + JSON result shape; public functions other
code imports (find_py_files, build_graph, total_loc, count_defs, loc_of_file).

### NOW
- [x] TOOL-A | applied 2026-06-25 | extracted `parse_ast(path)`, reused in extract_imports + count_defs | characterization gate PASS (build_map output byte-identical on fixture incl. syntax-error path) | bench −0.0203 (net +6 LOC, +1 def)
      proposal: catalog #2/#7 — the two functions shared an identical
      `open → ast.parse → except (SyntaxError, UnicodeDecodeError)` block,
      differing only in the fallback value (set() vs (0,0)). Added
      `parse_ast(path) -> ast.Module | None`; each caller does `tree = parse_ast(path);
      if tree is None: return <fallback>`. Single source of truth for "parse a
      .py file safely."
      OUTCOME / honest finding: behavior preserved (byte-identical), duplication
      gone — but the bench scored it NEGATIVE because the helper+guards cost more
      lines than the 8-line dup saved. Per this package's own rule of three
      ("two occurrences usually PARK") and net-LOC math, TOOL-A should have been
      tiered PARKED, not NOW: it's a maintainability win, not a LOC win. The audit
      was over-eager. Kept the change (single-source-of-truth is still good) but
      recording the score honestly. Lesson: small DRY extractions (#7) rarely cut
      LOC; the LOC wins are #1/#4 (collapse N parallel classes / CRUD) — which this
      466-line tooling repo simply doesn't contain.

### NEXT
- [ ] TOOL-B | extract `read_text(path)` safe-read in build_map; reuse in score.count_shims + contract_preserved | ~4 net LOC | in-seam | tests: characterization (score.py output unchanged)
      proposal: catalog #7 — both do `try: open(f).read() except: skip`. Add
      `read_text(path) -> str` ("" on failure); count_shims/contract_preserved
      iterate `read_text(f)`. Equivalent because "" contributes 0 shims / empty
      blob, same as the old skip.
      risk: match build_map.loc_of_file's exception set (OSError, UnicodeDecodeError).

### PARKED
- TOOL-C | unify the 4 file-walkers in score (total_coupling/total_defs/count_shims/
  contract_preserved) into one generic `aggregate_over_files(root, per_file, reduce)`.
  Rejected per catalog "what is NOT a smart reduction": total_coupling needs all
  files at once (graph), the others are per-file map-reduce with different reducers
  and different per-file ops (line-count vs def-count vs text-scan). A unified
  signature would be flag-soup and hurt clarity. Over-merge — do not.

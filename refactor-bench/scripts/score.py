#!/usr/bin/env python3
"""
score.py — refactor-bench scoring function.

Scores a refactoring attempt by comparing a BEFORE and AFTER checkout of a repo,
plus the recorded public contract. The objective formalizes the thing labs
aren't optimizing: reduce code WITHOUT increasing coupling or breaking
contracts, and clean up any shims you introduce.

  score = w_loc   * loc_removed_frac
        - w_coup  * coupling_increase_frac
        - w_shim  * shim_penalty
        - HARD_FAIL if any public-contract symbol/route/table changed
        - HARD_FAIL if the AFTER test suite does not pass

A negative or zero score means the attempt made things worse or traded line
count for coupling — exactly the failure mode (façade-monoliths, permanent
dual-writes) that the strangler-fig literature warns about.

Usage:
  python score.py --before BEFORE_DIR --after AFTER_DIR \
                  --contract contract.json [--tests-passed true]

contract.json: {"symbols": [...], "routes": [...], "tables": [...]}
  — the public surface that MUST be preserved. Produced by refactor-map.

Reuses build_map.py's graph extraction so the coupling metric is identical to
the one the audit ranks by. Expects build_map.py importable (same repo) or on
PYTHONPATH; falls back to a local import.
"""
import argparse, json, os, sys

# reuse the map's extractor so coupling is measured identically
_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_here, "..", "..", "refactor-map", "scripts"))
try:
    import build_map as bm
except ImportError:
    print("ERROR: build_map.py not importable; put refactor-map/scripts on "
          "PYTHONPATH.", file=sys.stderr)
    sys.exit(2)

W_LOC, W_COUP, W_SHIM = 1.0, 1.5, 0.5   # coupling penalized HARDER than LOC reward
SHIM_MARKERS = ("# compat", "# shim", "# adapter", "# legacy bridge",
                "DeprecationWarning", "TODO: remove", "dual-write", "dual write")


def total_loc(root):
    return bm.total_loc(root)        # shared helper; returns (lines, files)


def total_coupling(root):
    """Sum of cross-seam edge weights, using the same seam detection as the map.
    Measuring on the SAME clustering before/after would be circular (clusters
    shift), so we measure raw inter-file edge count as a coupling proxy: total
    distinct import edges. More edges = more coupling. Stable and monotonic."""
    files = bm.find_py_files(root)
    edges = bm.build_graph(root, files)
    return sum(edges.values())


def total_defs(root):
    """Top-level classes + functions across the repo — an abstraction-density
    signal. A real 'merge N things into one' drops this (three classes become
    one). Reported alongside the score; not part of it, so scores stay
    comparable. A merge that cuts LOC without cutting defs is suspicious —
    likely lines deleted from bodies rather than abstractions unified."""
    classes = funcs = 0
    for f in bm.find_py_files(root):
        c, fn = bm.count_defs(f)
        classes += c; funcs += fn
    return classes + funcs


def count_shims(root):
    files = bm.find_py_files(root)
    hits = 0
    for f in files:
        try:
            text = open(f, encoding="utf-8").read().lower()
        except Exception:
            continue
        hits += sum(text.count(m.lower()) for m in SHIM_MARKERS)
    return hits


def contract_preserved(after_root, contract):
    """Check every required public symbol/route/table token still appears in
    the AFTER source. Coarse (textual) but catches deletions/renames of the
    frozen surface, which is the thing we hard-fail on."""
    files = bm.find_py_files(after_root)
    blob = ""
    for f in files:
        try:
            blob += open(f, encoding="utf-8").read()
        except Exception:
            pass
    missing = []
    for token in (contract.get("symbols", []) + contract.get("tables", [])):
        if token and token not in blob:
            missing.append(token)
    for r in contract.get("routes", []):
        # route token like "POST /invoices" -> check path present
        path = r.split()[-1] if isinstance(r, str) else r.get("path", "")
        if path and path not in blob:
            missing.append(path)
    return (len(missing) == 0), missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--contract", required=True)
    ap.add_argument("--tests-passed", default="true",
                    help="true/false: did the AFTER suite pass unchanged")
    args = ap.parse_args()

    contract = json.load(open(args.contract))

    before_loc, _ = total_loc(args.before)
    after_loc, _ = total_loc(args.after)
    before_coup = total_coupling(args.before)
    after_coup = total_coupling(args.after)
    before_defs = total_defs(args.before)
    after_defs = total_defs(args.after)
    shims = count_shims(args.after)

    loc_removed_frac = (before_loc - after_loc) / max(before_loc, 1)
    coupling_increase_frac = (after_coup - before_coup) / max(before_coup, 1)
    shim_penalty = shims / max(after_loc, 1) * 100   # shims per 100 lines

    ok_contract, missing = contract_preserved(args.after, contract)
    tests_ok = args.tests_passed.lower() == "true"

    hard_fail = (not ok_contract) or (not tests_ok)

    raw = (W_LOC * loc_removed_frac
           - W_COUP * coupling_increase_frac
           - W_SHIM * shim_penalty)
    score = float("-inf") if hard_fail else raw

    result = {
        "score": None if hard_fail else round(score, 4),
        "hard_fail": hard_fail,
        "components": {
            "loc_before": before_loc, "loc_after": after_loc,
            "loc_removed_frac": round(loc_removed_frac, 4),
            "coupling_before": before_coup, "coupling_after": after_coup,
            "coupling_increase_frac": round(coupling_increase_frac, 4),
            "defs_before": before_defs, "defs_after": after_defs,
            "defs_removed": before_defs - after_defs,
            "shims_found": shims, "shim_penalty": round(shim_penalty, 4),
        },
        "contract_preserved": ok_contract,
        "missing_contract_tokens": missing,
        "tests_passed": tests_ok,
        "weights": {"w_loc": W_LOC, "w_coup": W_COUP, "w_shim": W_SHIM},
    }
    print(json.dumps(result, indent=2))
    if hard_fail:
        reasons = []
        if not ok_contract: reasons.append(f"broke contract ({len(missing)} tokens)")
        if not tests_ok: reasons.append("tests failed")
        print("HARD FAIL:", "; ".join(reasons), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

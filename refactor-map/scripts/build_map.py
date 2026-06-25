#!/usr/bin/env python3
"""
build_map.py — extract a file-level dependency graph from a Python codebase,
cluster files into candidate seams, and emit the two-tier refactor map.

Stdlib only (ast, os, json, argparse, collections). No third-party deps so it
runs anywhere. Clustering uses a lightweight label-propagation community
detection so we don't pull in networkx.

Output:
  <out>/MAP.json                 top-level seams + weighted cross-seam edges
  <out>/seams/<seam>.json        per-seam manifest (files, contract stubs)

This is a DRAFT. Mechanical clustering finds densely-connected file groups; a
human/agent must then correct boundaries against business meaning (see SKILL.md
step 2) and fill in the public contract (step 3).
"""
import argparse, ast, json, os, sys
from collections import defaultdict, Counter


# Directories never worth mapping. VCS/venv/caches; applied migration history
# (Alembic state, not refactorable); and GENERATED code — it's regenerated from
# source, so refactoring it is wasted and gets overwritten on the next build.
# `generated` covers the starter template's app/generated/ (fastapi_typed_routes,
# react_router_routes, which also drive the TS client). `playground`/`tmp` are
# scratch. Override or extend with --exclude.
DEFAULT_SKIP = {".git", ".venv", "venv", "__pycache__", "node_modules",
                ".refactor", "migrations", "alembic", "generated",
                "playground", "tmp", ".mypy_cache", ".pytest_cache",
                ".ruff_cache"}


def find_py_files(root, extra_skip=frozenset()):
    skip = DEFAULT_SKIP | set(extra_skip)
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in skip and not d.startswith(".")]
        for f in filenames:
            if f.endswith(".py") and f != "playground.py":
                out.append(os.path.join(dirpath, f))
    return out


def loc_of_file(path):
    """Line count of one file; 0 if unreadable. Shared by build_map and score."""
    try:
        return sum(1 for _ in open(path, encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return 0


def total_loc(root):
    """(total_lines, files) for all .py under root. Shared helper."""
    files = find_py_files(root)
    return sum(loc_of_file(f) for f in files), files


def module_name(root, path):
    rel = os.path.relpath(path, root)
    rel = rel[:-3] if rel.endswith(".py") else rel
    return rel.replace(os.sep, ".")


def parse_ast(path):
    """Parse a .py file to an AST; None if it can't be read or parsed. Shared by
    extract_imports and count_defs so the open+parse+fallback idiom lives once."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None


def extract_imports(path):
    """Return the set of imported module strings in a file."""
    tree = parse_ast(path)
    if tree is None:
        return set()
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for n in node.names:
                mods.add(n.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                mods.add(node.module)
    return mods


def count_defs(path):
    """Count top-level class/def — a cheap size/complexity signal."""
    tree = parse_ast(path)
    if tree is None:
        return 0, 0
    classes = sum(isinstance(n, ast.ClassDef) for n in tree.body)
    funcs = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in tree.body)
    return classes, funcs


def build_graph(root, files):
    """Internal edges only (imports that resolve to files in this repo)."""
    mod_to_file = {module_name(root, f): f for f in files}
    # also index by trailing component so 'from app.services.billing import x'
    # matches a file whose module is '...services.billing'
    edges = defaultdict(int)            # (file_a, file_b) -> weight
    for f in files:
        src_mod = module_name(root, f)
        for imp in extract_imports(f):
            target = None
            if imp in mod_to_file:
                target = mod_to_file[imp]
            else:
                # longest-suffix match against known modules
                cands = [m for m in mod_to_file if imp == m or imp.startswith(m + ".") or m.endswith("." + imp)]
                if cands:
                    target = mod_to_file[max(cands, key=len)]
            if target and target != f:
                a, b = sorted((f, target))
                edges[(a, b)] += 1
    return edges


def detect_hubs(files, edges, ratio=2.5, top_pct=0.05):
    """A hub is a file imported/referenced by far more files than typical.
    Hubs bridge otherwise-separate communities and collapse label propagation
    into one blob. We flag a file as a hub if EITHER it sits in the top
    `top_pct` of fan-in AND has fan-in >= 4, OR its fan-in exceeds `ratio`x the
    median. Median (not mean) is used because a few big hubs inflate the mean
    and hide themselves. Tuned for real repos (hundreds+ of files); on tiny
    graphs it intentionally flags nothing, since there's nothing to split."""
    fan_in = Counter()
    for (a, b), w in edges.items():
        fan_in[a] += 1
        fan_in[b] += 1
    if len(fan_in) < 10:
        return set()                      # too small to cluster meaningfully
    counts = sorted(fan_in.values())
    median = counts[len(counts) // 2] or 1
    cutoff_idx = int(len(counts) * (1 - top_pct))
    pct_cutoff = counts[min(cutoff_idx, len(counts) - 1)]
    hubs = set()
    for f, c in fan_in.items():
        if (c >= pct_cutoff and c >= 4) or c >= ratio * median:
            hubs.add(f)
    return hubs


def label_propagation(files, edges, hubs=frozenset(), iterations=20):
    """Tiny community detection: each node starts in its own community, then
    repeatedly adopts the most common label among its neighbors (weighted).
    Hub nodes are excluded from the node set entirely (not just their edges),
    so they don't form singleton clusters and are handled as 'shared' upstream."""
    nodes = [f for f in files if f not in hubs]
    adj = defaultdict(list)
    for (a, b), w in edges.items():
        if a in hubs or b in hubs:
            continue
        adj[a].append((b, w))
        adj[b].append((a, w))
    label = {f: i for i, f in enumerate(nodes)}
    order = list(nodes)
    for _ in range(iterations):
        changed = False
        for f in order:
            if not adj[f]:
                continue
            tally = Counter()
            for nb, w in adj[f]:
                tally[label[nb]] += w
            best = max(tally.items(), key=lambda kv: (kv[1], -kv[0]))[0]
            if label[f] != best:
                label[f] = best
                changed = True
        if not changed:
            break
    # renumber communities densely
    seams = defaultdict(list)
    for f, lab in label.items():
        seams[lab].append(f)
    return {f"cluster_{i}": members for i, (_, members) in enumerate(sorted(seams.items()))}


def cross_seam_edges(seam_of, edges):
    cross = defaultdict(int)
    for (a, b), w in edges.items():
        sa, sb = seam_of[a], seam_of[b]
        if sa != sb:
            key = tuple(sorted((sa, sb)))
            cross[key] += w
    return cross


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--out", default=".refactor/")
    ap.add_argument("--min-seam", type=int, default=2,
                    help="merge singleton clusters smaller than this into 'misc'")
    ap.add_argument("--exclude", default="",
                    help="comma-separated extra dir names to skip, beyond the "
                         "defaults (generated, migrations, playground, ...)")
    args = ap.parse_args()

    root = os.path.abspath(args.root)
    extra_skip = {d.strip() for d in args.exclude.split(",") if d.strip()}
    files = find_py_files(root, extra_skip)
    if not files:
        print("No .py files found under", root, file=sys.stderr)
        sys.exit(1)

    edges = build_graph(root, files)
    hubs = detect_hubs(files, edges)
    seams = label_propagation(files, edges, hubs=hubs)
    # label_propagation only clustered non-hub files; collect hubs explicitly
    clustered = {f for members in seams.values() for f in members}
    hub_files = [f for f in files if f not in clustered]

    # fold tiny clusters into 'misc' to reduce noise (hubs handled separately)
    misc = []
    cleaned = {}
    for name, members in seams.items():
        if len(members) < args.min_seam:
            misc.extend(members)
        else:
            cleaned[name] = members
    if misc:
        cleaned["misc"] = misc
    if hub_files:
        cleaned["shared"] = hub_files       # protected: never folded
    seams = cleaned

    seam_of = {f: name for name, members in seams.items() for f in members}
    cross = cross_seam_edges(seam_of, edges)

    # internal cohesion = internal edge weight per seam
    internal = defaultdict(int)
    for (a, b), w in edges.items():
        if seam_of[a] == seam_of[b]:
            internal[seam_of[a]] += w

    os.makedirs(os.path.join(args.out, "seams"), exist_ok=True)

    seam_summaries = []
    for name, members in sorted(seams.items()):
        classes = funcs = loc = 0
        file_rows = []
        for f in members:
            c, fn = count_defs(f)
            n = loc_of_file(f)
            classes += c; funcs += fn; loc += n
            file_rows.append({"file": os.path.relpath(f, root), "classes": c,
                              "funcs": fn, "loc": n})
        out_w = sum(w for (x, y), w in cross.items() if name in (x, y))
        manifest = {
            "seam": name,
            "business_name": None,   # FILL IN: rename to a business concept
            "files": sorted(file_rows, key=lambda r: -r["loc"]),
            "totals": {"files": len(members), "classes": classes,
                       "funcs": funcs, "loc": loc},
            "internal_cohesion": internal.get(name, 0),
            "outgoing_coupling": out_w,
            "public_contract": {       # FILL IN during map step 3
                "exported_symbols": [], "routes": [], "events": [],
                "celery_tasks": [], "owns_tables": [], "reads_tables": []},
            "notes": []
        }
        with open(os.path.join(args.out, "seams", f"{name}.json"), "w") as fh:
            json.dump(manifest, fh, indent=2)
        seam_summaries.append({
            "seam": name, "business_name": None, "files": len(members),
            "loc": loc, "internal_cohesion": internal.get(name, 0),
            "outgoing_coupling": out_w})

    map_doc = {
        "root": root,
        "generated_by": "build_map.py (draft — correct boundaries by hand)",
        "seams": sorted(seam_summaries, key=lambda s: -s["outgoing_coupling"]),
        "cross_seam_edges": sorted(
            [{"a": a, "b": b, "weight": w} for (a, b), w in cross.items()],
            key=lambda e: -e["weight"]),
        "coupling_hotspots": sorted(
            [{"a": a, "b": b, "weight": w} for (a, b), w in cross.items()],
            key=lambda e: -e["weight"])[:5],
    }
    with open(os.path.join(args.out, "MAP.json"), "w") as fh:
        json.dump(map_doc, fh, indent=2)

    print(f"Wrote {args.out}MAP.json: {len(seams)} seams, "
          f"{len(cross)} cross-seam edges.")
    if hubs:
        print(f"Hub files (high fan-in, grouped as 'shared' — candidate "
              f"god-modules to split): {sorted(os.path.relpath(h, root) for h in hubs)}")
    print("Heaviest cross-seam edges (coupling hotspots):")
    for e in map_doc["coupling_hotspots"]:
        print(f"  {e['a']} <-> {e['b']}  weight={e['weight']}")
    print("\nDRAFT — now correct seam boundaries against business meaning "
          "and fill in public_contract per seam (see SKILL.md steps 2-3).")


if __name__ == "__main__":
    main()

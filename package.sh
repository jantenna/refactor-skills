#!/usr/bin/env bash
# Package each skill source dir into dist/<skill>.skill (a zip).
# Source dirs are the source of truth; the .skill zips are build artifacts.
set -euo pipefail

SKILLS=(refactor-map refactor-audit refactor-apply refactor-bench)
OUT=dist
mkdir -p "$OUT"
rm -f "$OUT"/*.skill

for s in "${SKILLS[@]}"; do
  if [[ ! -f "$s/SKILL.md" ]]; then
    echo "skip $s (no SKILL.md)" >&2; continue
  fi
  ( cd "$s" && zip -q -r "../$OUT/$s.skill" . -x '*__pycache__*' '*.pyc' '.DS_Store' )
  echo "packaged $OUT/$s.skill"
done

echo "Done. Artifacts in $OUT/ (git-ignored)."

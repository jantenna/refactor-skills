# Shell probes (fallback when build_map.py can't run)

Use these when the codebase isn't Python or the AST parser fails. Build the
edge list by hand from the output, then construct MAP.json per references/schema.md.

## Heaviest files (size signal)
```bash
find . -type f \( -name '*.py' -o -name '*.ts' -o -name '*.js' -o -name '*.go' \) \
  -not -path '*/.*' -not -path '*/node_modules/*' | xargs wc -l | sort -rn | head -40
```

## Fan-in: which files/modules are imported the most (hub detection)
```bash
# Python
grep -rhoE 'from [\w.]+ import|import [\w.]+' --include='*.py' . \
  | sed -E 's/^(from|import) //; s/ import.*//' | sort | uniq -c | sort -rn | head -30
# JS/TS
grep -rhoE "from ['\"][^'\"]+['\"]" --include='*.ts' --include='*.js' . \
  | sort | uniq -c | sort -rn | head -30
```
A handful of modules with fan-in far above the rest are hubs → the `shared` seam,
and a standing split-candidate.

## Duplicate symbol names (cheap duplication signal)
```bash
grep -rhoE '^(class|def|func|function|interface) +\w+' --include='*.py' . \
  | awk '{print $2}' | sort | uniq -c | sort -rn | head -40
```
Repeated names across files are *candidate* dupes — confirm semantically; same
name ≠ same abstraction, and different names CAN be the same abstraction.

## Directory-level coupling (cheap seam proxy)
Top-level dirs are often a decent first guess at seams. Count cross-dir imports:
```bash
grep -rhoE 'from [\w.]+ import' --include='*.py' . \
  | sed -E 's/from ([\w]+).*/\1/' | sort | uniq -c | sort -rn
```

## FastAPI/SQLModel seam markers
```bash
grep -rlE '@(app|router)\.(get|post|put|patch|delete)' --include='*.py' .   # route owners
grep -rlE 'class \w+\(SQLModel.*table=True' --include='*.py' .              # table owners
grep -rlE '@(celery|shared_task|app\.task)' --include='*.py' .              # task owners
grep -rlE 'Depends\(' --include='*.py' .                                    # DI seams
```
Route/table/task owners define each seam's public contract surface.

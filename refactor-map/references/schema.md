# Map JSON Schema

Two artifacts, both under `.refactor/`.

## MAP.json (top-level — must stay small, fits in context)

```json
{
  "root": "/abs/path",
  "generated_by": "build_map.py | hand-edited",
  "seams": [
    {
      "seam": "cluster_3",
      "business_name": "billing",        // null until corrected by hand (map step 2)
      "files": 19,
      "loc": 2400,
      "internal_cohesion": 88,           // internal edge weight; higher = more self-contained
      "outgoing_coupling": 26            // sum of cross-seam edge weights touching this seam
    }
  ],
  "cross_seam_edges": [
    {"a": "billing", "b": "shared", "weight": 19}   // weight = # distinct cross refs
  ],
  "coupling_hotspots": [ /* top 5 edges by weight */ ]
}
```

**Blast radius of a change inside seam S** = sum of weights on S's outgoing edges, optionally distance-2 for transitive ripple. This is the number `refactor-audit` ranks by.

## seams/<seam>.json (per-seam — loaded only when working that seam)

```json
{
  "seam": "cluster_3",
  "business_name": "billing",
  "files": [ {"file": "app/billing/service.py", "classes": 3, "funcs": 9, "loc": 220} ],
  "totals": {"files": 19, "classes": 22, "funcs": 140, "loc": 2400},
  "internal_cohesion": 88,
  "outgoing_coupling": 26,
  "public_contract": {
    "exported_symbols": ["BillingService", "charge"],
    "routes": [{"method": "POST", "path": "/invoices", "response_model": "InvoiceOut"}],
    "events": ["invoice.created"],
    "celery_tasks": ["billing.reconcile"],
    "owns_tables": ["invoice", "payment"],
    "reads_tables": ["order"]
  },
  "notes": ["fused with orders via shared charge() — split candidate"]
}
```

The `public_contract` is the frozen surface. `refactor-apply` is forbidden from changing anything listed here. `owns_tables` vs `reads_tables` decides who may write an Alembic migration for a table (only the owning seam).

## Hand-editing rules

- `business_name` and `public_contract` are the human/agent's job; the script leaves them blank/stubbed.
- After edits, validate JSON parses and every file appears in exactly one seam.
- The `shared` seam (hub files) is a standing split-candidate, not a real domain — its high coupling is expected and is the signal to break it up into per-domain interfaces.

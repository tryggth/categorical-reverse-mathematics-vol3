# Categorical Reverse Mathematics — Volume III — Standalone `lean-export` Workspace

Auto-generated from `main` by `scripts/export_lean_branch.py`.
Packages standalone Lean 4 (`leanprover/lean4:v4.28.0`) modules without DuckDB, LaTeX, or `.lake/` caches:

- `mathlib_vol3/`: Emitted `HomotopyCRM/Vol3/*.lean` modules + `AuditEnv.lean` (with Gate R2 `_inhabited` verification) + `Tomography.lean` + `audit_nodes_manifest.json`
- `EXPORT_MANIFEST.json`: Node-to-declaration ownership and hash manifest (`spec_hash`, `body_hash`)

## Quick Verification

```bash
cd mathlib_vol3
lake exe cache get
lake build HomotopyCRM audit_env
lake exe audit_env audit_nodes_manifest.json
```

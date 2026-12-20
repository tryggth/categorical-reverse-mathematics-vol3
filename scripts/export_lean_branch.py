#!/usr/bin/env python3
"""Stage and commit standalone Volume III Lean 4 workspace onto branch `lean-export`."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path
from typing import Any

import duckdb

from emit_lean import emit_all

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = REPO_ROOT / "build"
STAGE_DIR = BUILD_DIR / "lean_export_stage"
DB_PATH = BUILD_DIR / "vol3.duckdb"
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
PUB_LOCK_PATH = REPO_ROOT / "manifest" / "publication_lock.json"
AUDIT_MANIFEST_PATH = BUILD_DIR / "audit_nodes_manifest.json"


def run_git(args: list[str], env: dict[str, str] | None = None, input_text: str | None = None) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(REPO_ROOT), env=env, input=input_text,
        capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc.stdout.strip()


def commit_stage_to_branch(stage_dir: Path, branch_name: str, commit_message: str) -> str:
    """Commit staged directory directly onto refs/heads/<branch_name> via GIT_INDEX_FILE without checkout."""
    files = sorted(p for p in stage_dir.rglob("*") if p.is_file() or p.is_symlink())
    for p in files:
        if ".lake" in p.parts:
            raise RuntimeError(f"Forbidden .lake path found in staging directory: {p}")
    tmp_index = BUILD_DIR / f"tmp_{branch_name.replace('/', '_')}.index"
    if tmp_index.exists():
        tmp_index.unlink()
    env = os.environ.copy()
    env["GIT_INDEX_FILE"] = str(tmp_index)
    try:
        rel_paths = [p.relative_to(stage_dir).as_posix() for p in files]
        abs_paths_input = "\n".join(str(p) for p in files) + "\n"
        blob_shas = run_git(["hash-object", "-w", "--stdin-paths"], env=env, input_text=abs_paths_input).splitlines()
        if len(blob_shas) != len(rel_paths):
            raise RuntimeError(f"hash-object count mismatch: {len(blob_shas)} != {len(rel_paths)}")
        index_lines = [f"100644 blob {sha}\t{rel}" for sha, rel in zip(blob_shas, rel_paths)]
        run_git(["update-index", "--index-info"], env=env, input_text="\n".join(index_lines) + "\n")
        tree_sha = run_git(["write-tree"], env=env)
        parent_proc = subprocess.run(
            ["git", "rev-parse", "--verify", f"refs/heads/{branch_name}"],
            cwd=str(REPO_ROOT), capture_output=True, text=True, check=False,
        )
        if parent_proc.returncode == 0:
            parent_sha = parent_proc.stdout.strip()
            existing_tree = run_git(["rev-parse", f"{parent_sha}^{{tree}}"])
            if existing_tree == tree_sha:
                return parent_sha
            commit_sha = run_git(["commit-tree", tree_sha, "-p", parent_sha, "-m", commit_message])
        else:
            commit_sha = run_git(["commit-tree", tree_sha, "-m", commit_message])
        run_git(["update-ref", f"refs/heads/{branch_name}", commit_sha])
        return commit_sha
    finally:
        if tmp_index.exists():
            tmp_index.unlink()


def build_stage() -> dict[str, Any]:
    if not (REPO_ROOT / "mathlib_vol3" / "HomotopyCRM" / "Vol3" / "All.lean").exists():
        emit_all()
    manifest = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    STAGE_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "lean-toolchain", STAGE_DIR / "lean-toolchain")

    mv_src, mv_dst = REPO_ROOT / "mathlib_vol3", STAGE_DIR / "mathlib_vol3"
    for rel in ("lakefile.toml", "lake-manifest.json", "lean-toolchain", "AuditEnv.lean", "Tomography.lean", "HomotopyCRM.lean"):
        src_p = mv_src / rel
        if src_p.exists():
            (mv_dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_p, mv_dst / rel)
    emitted_modules: list[str] = []
    for src_p in sorted((mv_src / "HomotopyCRM").rglob("*.lean")):
        if ".lake" in src_p.parts:
            continue
        dst_p = mv_dst / src_p.relative_to(mv_src)
        dst_p.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_p, dst_p)
        if src_p.parent.name == "Vol3" and src_p.stem != "All":
            emitted_modules.append(f"HomotopyCRM.Vol3.{src_p.stem}")
    if AUDIT_MANIFEST_PATH.exists():
        shutil.copy2(AUDIT_MANIFEST_PATH, mv_dst / "audit_nodes_manifest.json")

    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows = con.execute("""
        SELECT id, kind, title, formal_pkg, stratum, module, decl_names_json, expected_axioms_json, spec_hash, body_hash
        FROM nodes WHERE formal_pkg = 'mathlib_vol3' ORDER BY seq_order, id
    """).fetchall()
    con.close()
    formal_nodes = [{
        "id": r[0], "kind": r[1], "title": r[2], "formal_pkg": r[3], "stratum": r[4],
        "module": r[5], "decl_names": json.loads(r[6]), "expected_axioms": json.loads(r[7]),
        "spec_hash": r[8], "body_hash": r[9],
    } for r in rows]

    export_manifest = {
        "schema": "vol3.lean_export.v1",
        "working_title": manifest["working_title"],
        "working_subtitle": manifest["working_subtitle"],
        "title_locked": bool(manifest.get("title_locked", False)),
        "version": str(manifest.get("version", "")).strip(),
        "lean_toolchain": manifest["lean_toolchain"],
        "vol1_concept_doi": str(manifest["vol1_concept_doi"]).strip(),
        "vol1_pinned_head": str(manifest["vol1_pinned_head"]).strip(),
        "vol2_concept_doi": str(manifest["vol2_concept_doi"]).strip(),
        "vol2_pinned_head": str(manifest["vol2_pinned_head"]).strip(),
        "support_modules": ["HomotopyCRM.EmeraldInt"],
        "emitted_modules": emitted_modules,
        "formal_node_count": len(formal_nodes),
        "formal_nodes": formal_nodes,
    }
    (STAGE_DIR / "EXPORT_MANIFEST.json").write_text(json.dumps(export_manifest, indent=2) + "\n", encoding="utf-8")

    readme_lines = [
        f"# {manifest['working_title']} — Standalone `lean-export` Workspace",
        "",
        "Auto-generated from `main` by `scripts/export_lean_branch.py`.",
        f"Packages standalone Lean 4 (`{manifest['lean_toolchain']}`) modules without DuckDB, LaTeX, or `.lake/` caches:",
        "",
        "- `mathlib_vol3/`: Emitted `HomotopyCRM/Vol3/*.lean` modules + `AuditEnv.lean` (with Gate R2 `_inhabited` verification) + `Tomography.lean` + `audit_nodes_manifest.json`",
        "- `EXPORT_MANIFEST.json`: Node-to-declaration ownership and hash manifest (`spec_hash`, `body_hash`)",
        "",
        "## Quick Verification",
        "",
        "```bash",
        "cd mathlib_vol3",
        "lake exe cache get",
        "lake build HomotopyCRM audit_env",
        "lake exe audit_env audit_nodes_manifest.json",
        "```",
        "",
    ]
    (STAGE_DIR / "README_LEAN_EXPORT.md").write_text("\n".join(readme_lines), encoding="utf-8")
    return export_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage and commit standalone lean-export branch.")
    parser.add_argument("--stage-only", action="store_true", help="Stage files without updating refs/heads/lean-export.")
    args = parser.parse_args()
    export_manifest = build_stage()
    if args.stage_only:
        print(f"EXPORT_LEAN_STAGE_OK modules={len(export_manifest['emitted_modules'])} formal_nodes={export_manifest['formal_node_count']}")
        return 0
    rev_proc = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
    main_sha = rev_proc.stdout.strip() if rev_proc.returncode == 0 else "unborn"
    commit_msg = f"chore(lean-export): export standalone Vol III Lean 4 workspace (from main {main_sha})"
    commit_sha = commit_stage_to_branch(STAGE_DIR, "lean-export", commit_msg)
    pub_lock = json.loads(PUB_LOCK_PATH.read_text(encoding="utf-8")) if PUB_LOCK_PATH.exists() else {}
    pub_lock.setdefault("schema", "vol3.publication_lock.v1")
    pub_lock["lean_export_commit"] = commit_sha
    PUB_LOCK_PATH.write_text(json.dumps(pub_lock, indent=2) + "\n", encoding="utf-8")
    print(f"EXPORT_LEAN_BRANCH_OK branch=lean-export commit={commit_sha} modules={len(export_manifest['emitted_modules'])} formal_nodes={export_manifest['formal_node_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

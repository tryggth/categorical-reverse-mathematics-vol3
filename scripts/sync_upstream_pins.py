#!/usr/bin/env python3
"""Offline contract auditor and on-demand upstream pin bumper for Volume I and Volume II."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

from fence_check import (
    MANIFEST_PATH,
    PIN_MANIFEST_NAME,
    REPO_ROOT,
    cmd_verify,
    collect_pin_digests,
    load_manifest,
    resolve_pin_dir,
)

VOL1_NODES_DIR = REPO_ROOT / "nodes" / "vol1"
VOL2_NODES_DIR = REPO_ROOT / "nodes" / "vol2"
REPORT_PATH = REPO_ROOT / "logs" / "upstream_contracts_audit.json"
LEAN_IDENT_RE = re.compile(r"HomotopyCRM\.[A-Za-z0-9_.]+")


def unlock_tree_writable(root: Path) -> None:
    if not root.exists():
        return
    os.chmod(root, 0o755)
    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        for dname in dirnames:
            dp = Path(dirpath) / dname
            if not dp.is_symlink():
                os.chmod(dp, 0o755)
        for fname in filenames:
            fp = Path(dirpath) / fname
            if not fp.is_symlink():
                os.chmod(fp, 0o644)


def lock_tree_readonly(root: Path) -> None:
    for dirpath, dirnames, filenames in os.walk(root, topdown=False, followlinks=False):
        for fname in filenames:
            fp = Path(dirpath) / fname
            if not fp.is_symlink():
                os.chmod(fp, 0o444)
        for dname in dirnames:
            dp = Path(dirpath) / dname
            if not dp.is_symlink():
                os.chmod(dp, 0o555)
    os.chmod(root, 0o555)


def parse_tex_anchor(anchor: str) -> tuple[str, int | None]:
    if ":" in anchor:
        path_part, line_part = anchor.rsplit(":", 1)
        if line_part.isdigit():
            return path_part.strip(), int(line_part)
    return anchor.strip(), None


def audit_vol1_contracts(pin_dir: Path) -> tuple[list[dict[str, Any]], int]:
    lean_corpus = ""
    lean_root = pin_dir / "HomotopyCRM"
    if lean_root.exists():
        lean_corpus = "\n".join(
            p.read_text(encoding="utf-8", errors="replace")
            for p in sorted(lean_root.rglob("*.lean"))
            if not p.is_symlink()
        )
    audits: list[dict[str, Any]] = []
    bad = 0
    for path in sorted(VOL1_NODES_DIR.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        spec = data.get("spec", {})
        anchor = str(spec.get("vol1_tex_anchor", ""))
        label = str(spec.get("vol1_label", ""))
        lean_sym_raw = str(spec.get("vol1_lean_symbol", ""))
        rel_tex, expected_line = parse_tex_anchor(anchor)
        tex_path = pin_dir / rel_tex if rel_tex else None
        tex_exists = bool(tex_path and tex_path.is_file())
        label_lines: list[int] = []
        if tex_exists and label and tex_path is not None:
            needle = f"\\label{{{label}}}"
            for idx, ln in enumerate(tex_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if needle in ln:
                    label_lines.append(idx)
        refs = sorted(set(LEAN_IDENT_RE.findall(lean_sym_raw)))
        missing_syms = [s for s in refs if s.split(".")[-1] not in lean_corpus]
        drifted = (not tex_exists) or (bool(label) and not label_lines) or bool(missing_syms)
        if drifted:
            bad += 1
        audits.append({
            "volume": "vol1",
            "node_id": data["id"],
            "file_path": path.relative_to(REPO_ROOT).as_posix(),
            "anchor": anchor,
            "label": label,
            "tex_exists": tex_exists,
            "expected_line": expected_line,
            "actual_label_lines": label_lines,
            "missing_lean_symbols": missing_syms,
            "ok": not drifted,
        })
    return audits, bad


def audit_vol2_contracts(pin_dir: Path) -> tuple[list[dict[str, Any]], int]:
    audits: list[dict[str, Any]] = []
    bad = 0
    for path in sorted(VOL2_NODES_DIR.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        spec = data.get("spec", {})
        node_rel = str(spec.get("vol2_node_path", ""))
        node_file = pin_dir / node_rel if node_rel else None
        exists = bool(node_file and node_file.is_file())
        expected_id = str(spec.get("vol2_node_id", ""))
        lean_sym = str(spec.get("vol2_lean_symbol", ""))
        id_ok = False
        sym_ok = False
        if exists and node_file is not None:
            txt = node_file.read_text(encoding="utf-8", errors="replace")
            v2_data = tomllib.loads(txt)
            id_ok = v2_data.get("id") == expected_id
            decls = v2_data.get("spec", {}).get("mathlib", {}).get("decl_names", [])
            sym_ok = (not lean_sym) or (lean_sym in decls)
        ok = exists and id_ok and sym_ok
        if not ok:
            bad += 1
        audits.append({
            "volume": "vol2",
            "node_id": data["id"],
            "file_path": path.relative_to(REPO_ROOT).as_posix(),
            "vol2_node_path": node_rel,
            "file_exists": exists,
            "id_ok": id_ok,
            "lean_symbol_ok": sym_ok,
            "ok": ok,
        })
    return audits, bad


def bump_upstream_pin(vol: str, ref: str) -> int:
    manifest = load_manifest()
    upstream_raw = os.environ.get(f"CRM_{vol.upper()}_ROOT", str(manifest[f"{vol}_root_default"]))
    upstream_path = Path(upstream_raw)
    if not upstream_path.is_absolute():
        upstream_path = (REPO_ROOT / upstream_path).resolve()
    if not upstream_path.exists():
        raise RuntimeError(f"Upstream {vol} repository not found: {upstream_path}")
    rev_proc = subprocess.run(
        ["git", "-C", str(upstream_path), "--no-optional-locks", "rev-parse", f"{ref}^{{commit}}"],
        capture_output=True, text=True, check=False,
    )
    if rev_proc.returncode != 0:
        raise RuntimeError(f"Failed to resolve {vol} ref '{ref}': {rev_proc.stderr.strip()}")
    new_commit = rev_proc.stdout.strip()
    new_head = new_commit[:8]
    _, pin_dir = resolve_pin_dir(vol, manifest)
    old_meta = json.loads((pin_dir / PIN_MANIFEST_NAME).read_text(encoding="utf-8"))
    archive_paths = old_meta.get("archived_paths") or old_meta.get("archive_paths") or []
    unlock_tree_writable(pin_dir)
    shutil.rmtree(pin_dir)
    pin_dir.mkdir(parents=True, exist_ok=True)
    gp = subprocess.run(
        ["git", "-C", str(upstream_path), "--no-optional-locks", "archive", new_commit, "--", *archive_paths],
        capture_output=True, check=False,
    )
    if gp.returncode != 0:
        raise RuntimeError(f"git archive failed for {vol}@{new_commit}")
    tp = subprocess.run(["tar", "-x", "-C", str(pin_dir)], input=gp.stdout, capture_output=True, check=False)
    if tp.returncode != 0:
        raise RuntimeError(f"tar extract failed for {vol}@{new_commit}")
    files = collect_pin_digests(pin_dir)
    new_meta = {
        "ref": ref,
        "pinned_head": new_head,
        "pinned_commit": new_commit,
        "archived_paths": list(archive_paths),
        "file_count": len(files),
        "files": files,
    }
    (pin_dir / PIN_MANIFEST_NAME).write_text(json.dumps(new_meta, indent=2) + "\n", encoding="utf-8")
    lock_tree_readonly(pin_dir)
    mtxt = MANIFEST_PATH.read_text(encoding="utf-8")
    mtxt, cnt = re.subn(rf'^({vol}_pinned_head\s*=\s*)"[^"]*"', f'\\1"{new_head}"', mtxt, count=1, flags=re.MULTILINE)
    if cnt != 1:
        raise RuntimeError(f"Could not update {vol}_pinned_head in manifest.toml")
    MANIFEST_PATH.write_text(mtxt, encoding="utf-8")
    return cmd_verify()


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify or bump Volume I & Volume II upstream pins.")
    parser.add_argument("--verify-contracts", action="store_true", help="Offline verify vol1/vol2 external nodes.")
    parser.add_argument("--volume", choices=("vol1", "vol2"), help="Volume to bump when using --to.")
    parser.add_argument("--to", help="Target ref for on-demand pin bump (requires local upstream clone).")
    args = parser.parse_args()

    if args.to:
        if not args.volume:
            parser.error("--to requires --volume {vol1,vol2}")
        return bump_upstream_pin(args.volume, args.to)

    rc = cmd_verify()
    manifest = load_manifest()
    _, p1 = resolve_pin_dir("vol1", manifest)
    _, p2 = resolve_pin_dir("vol2", manifest)
    a1, bad1 = audit_vol1_contracts(p1)
    a2, bad2 = audit_vol2_contracts(p2)
    report = {
        "schema": "vol3.upstream_contracts_audit.v1",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "fence_ok": rc == 0,
        "vol1_contracts": a1,
        "vol2_contracts": a2,
        "bad_count": bad1 + bad2,
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"SYNC_UPSTREAM_PINS_VERIFY fence_ok={rc == 0} "
        f"vol1={len(a1)}({bad1}_bad) vol2={len(a2)}({bad2}_bad)"
    )
    return 0 if (rc == 0 and bad1 == 0 and bad2 == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())

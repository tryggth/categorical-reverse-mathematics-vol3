#!/usr/bin/env python3
"""Master verification gatekeeper for Volume III: DuckDB + AuditEnv (Gate R2) + Red-Team Gates R1-R4 + Royal Octavo TeX."""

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

import duckdb

from compile_db import LOCK_PATH, PUB_LOCK_PATH, REPO_ROOT, compile_network
from emit_lean import emit_all, parse_and_map_lean_diagnostics
from emit_public_docs import check_docs_fresh
from emit_tex import BUILD_TEX_DIR, emit_claims_ledger, emit_monograph, load_context, resolve_tex_error
from slice_course import COURSE_PACKS, emit_course_pack

LOGS_DIR = REPO_ROOT / "logs"
BUILD_DIR = REPO_ROOT / "build"
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
LEDGER_PATH = REPO_ROOT / "manifest" / "basis_change_ledger.toml"
MATHLIB_VOL3_DIR = REPO_ROOT / "mathlib_vol3"
AI_CAPSULE_SCRIPT = REPO_ROOT / "scripts" / "emit_ai_capsule.py"
MAX_CAPSULE_LINES = 450

SYM_RE = re.compile(r"\{\{sym:([A-Za-z0-9_.:-]+)\}\}")
OVERFULL_RE = re.compile(r"Overfull \\(?:hbox|vbox)")
MAKEINDEX_SUMMARY_RE = re.compile(r"\((\d+)\s+entries accepted,\s+(\d+)\s+rejected\)")
TEX_ERROR_RE = re.compile(r"^(.+\.tex):(\d+):\s*(.*)$")
TEX_BAD_PATTERNS = (
    "Undefined control sequence", "LaTeX Warning: Reference",
    "There were undefined references", "There were undefined citations",
    "Citation", "Emergency stop", "! ",
)
OVERCLAIM_PATTERNS = (
    (re.compile(r"\b(?:proves|establishes)\s+(?:the\s+)?(?:Riemann|Goldbach|ABC|Collatz)\s+(?:hypothesis|conjecture)\b", re.I), "UNSCOPED_NUMBER_THEORY_OVERCLAIM"),
    (re.compile(r"\bcompletely\s+eliminates\s+all\s+axioms\b", re.I), "UNSCOPED_AXIOM_OVERCLAIM"),
    (re.compile(r"\bunconditionally\s+validates\s+openai2026_atg\b", re.I), "PREPRINT_NEUTRALITY_VIOLATION"),
)
BANNED_CUE_RE = re.compile(
    r"\b(?:clearly|obviously|seamlessly|interestingly|in\s+this\s+section|as\s+shown\s+above)\b",
    re.IGNORECASE,
)


def resolve_lake_bin() -> str:
    if env_lake := os.environ.get("LAKE_BIN"):
        return env_lake
    local_lake = BUILD_DIR / "lean_toolchain" / "bin" / "lake"
    if local_lake.exists():
        return str(local_lake)
    if which_lake := shutil.which("lake"):
        return which_lake
    return "lake"


LAKE_BIN = resolve_lake_bin()


def run_logged(cmd: list[str], log_path: Path, cwd: Path | None = None, env: dict[str, str] | None = None) -> tuple[int, str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(cmd, cwd=str(cwd or REPO_ROOT), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    combined = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    log_path.write_text(combined, encoding="utf-8")
    return proc.returncode, combined


def run_gate_r1_forgetful_diff(compile_report: dict[str, Any]) -> tuple[bool, dict[str, Any]]:
    """Gate R1: compare stripped skeleton F(node) against [body].tex, macros, over-claims, and prose locks."""
    con = duckdb.connect(str(BUILD_DIR / "vol3.duckdb"), read_only=True)
    sym_keys = {r[0] for r in con.execute("SELECT macro_key FROM symbols").fetchall()}
    rows = con.execute("""
        SELECT n.id, n.kind, n.stratum, n.spec_hash, n.raw_json, cg.witness_scope
        FROM nodes n LEFT JOIN claim_groundings cg ON cg.node_id = n.id
        WHERE n.kind NOT IN ('work_item', 'pub_target') ORDER BY n.id
    """).fetchall()
    con.close()

    violations: list[dict[str, str]] = []
    checked = 0
    cues_checked = 0
    for nid, kind, stratum, sh, raw_s, wscope in rows:
        checked += 1
        raw = json.loads(raw_s)
        if kind != "symbol":
            cues_checked += 1
            cue = raw.get("capsule", {}).get("geometric_cue") if isinstance(raw.get("capsule"), dict) else None
            if not isinstance(cue, str) or not cue.strip():
                violations.append({"node_id": nid, "code": "R1_MISSING_GEOMETRIC_CUE", "detail": "missing [capsule].geometric_cue"})
            else:
                wc = len(cue.strip().split())
                if not (1 <= wc <= 25):
                    violations.append({"node_id": nid, "code": "R1_GEOMETRIC_CUE_WORD_COUNT", "detail": f"words={wc}"})
                if m_rhet := BANNED_CUE_RE.search(cue):
                    violations.append({"node_id": nid, "code": "R1_GEOMETRIC_CUE_RHETORIC", "detail": m_rhet.group(0)})
        tex = str(raw.get("body", {}).get("tex", ""))
        for sk in SYM_RE.findall(tex):
            if sk not in sym_keys:
                violations.append({"node_id": nid, "code": "R1_UNDEFINED_SYM", "detail": sk})
        if wscope and "Lean 4" in tex and "witness" not in tex.lower() and "scope" not in tex.lower():
            violations.append({"node_id": nid, "code": "R1_WITNESS_SCOPE_HIDDEN", "detail": str(wscope)[:120]})
        if stratum in ("amber", "crimson") and "axiom-free" in tex.lower():
            violations.append({"node_id": nid, "code": "R1_STRATUM_OVERCLAIM", "detail": f"stratum={stratum} claims axiom-free"})
        for pat, code in OVERCLAIM_PATTERNS:
            if pat.search(tex):
                violations.append({"node_id": nid, "code": code, "detail": pat.pattern})
        if kind == "inline_claim" and "openai2026_atg" in str(raw.get("cite_keys", [])):
            if not any(w in tex.lower() for w in ("preliminary", "neutral", "benchmark")):
                violations.append({"node_id": nid, "code": "R1_ATG_NEUTRALITY_MISSING", "detail": "Missing preliminary/neutral scoping"})

    prose_mismatches = compile_report.get("prose_lock_mismatches", [])
    for pm in prose_mismatches:
        violations.append({"node_id": pm["consumer_id"], "code": "R1_PROSE_LOCK_MISMATCH", "detail": pm["target_id"]})

    report = {
        "schema": "vol3.redteam_r1_forgetful_diff.v1",
        "capsule_schema_version": "2.0-geometric-cue",
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "ok": len(violations) == 0,
        "checked_nodes": checked,
        "geometric_cues_checked": cues_checked,
        "prose_lock_mismatches": len(prose_mismatches),
        "violations": violations,
    }
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    (LOGS_DIR / "redteam_r1_forgetful_diff.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report["ok"], report


def run_gate_r3_poisson_lock(compile_report: dict[str, Any], enforce: bool) -> tuple[bool, dict[str, Any]]:
    """Gate R3: reject any locked spec_hash mutation lacking a matching basis_change_ledger.toml entry."""
    lock_nodes = json.loads(LOCK_PATH.read_text(encoding="utf-8")).get("nodes", {}) if LOCK_PATH.exists() else {}
    ledger_entries = tomllib.loads(LEDGER_PATH.read_text(encoding="utf-8")).get("change", []) if LEDGER_PATH.exists() else []
    ledger_index = {
        (str(e.get("node_id", "")), str(e.get("old_spec_hash", "")), str(e.get("new_spec_hash", ""))): e
        for e in ledger_entries
        if str(e.get("separating_touchstone", "")).strip() and str(e.get("rationale", "")).strip()
    }
    bulges: list[dict[str, str]] = []
    accepted: list[dict[str, str]] = []
    for nid, lrec in sorted(lock_nodes.items()):
        cur = compile_report["nodes"].get(nid)
        if cur is None:
            continue
        old_h, new_h = str(lrec.get("spec_hash", "")), str(cur.get("spec_hash", ""))
        if old_h and new_h != old_h:
            key = (nid, old_h, new_h)
            if key in ledger_index:
                accepted.append({"node_id": nid, "old_spec_hash": old_h, "new_spec_hash": new_h})
            else:
                bulges.append({"node_id": nid, "old_spec_hash": old_h, "new_spec_hash": new_h, "code": "POISSON_BULGE_DETECTED"})
    ok = (not enforce) or len(bulges) == 0
    report = {
        "schema": "vol3.redteam_r3_poisson_lock.v1",
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "enforced": enforce,
        "ok": ok,
        "locked_nodes_checked": len(lock_nodes),
        "accepted_basis_changes": accepted,
        "bulges": bulges,
    }
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    (LOGS_DIR / "redteam_r3_poisson_lock.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return ok, report


def run_gate_r4_obligation_sieve(
    tomo_report: dict[str, Any] | None,
    pdfs: dict[str, Any],
    ai_capsule_ok: bool,
) -> tuple[bool, dict[str, Any]]:
    """Gate R4: unused_structure_projections==[], unseparated_pairs==0, overfull==0, ai_capsule --check PASS."""
    unused_proj = int((tomo_report or {}).get("total_unused_projection_findings", -1))
    unused_ok = unused_proj == 0

    trans_rc, _ = run_logged([sys.executable, str(REPO_ROOT / "scripts" / "mine_transversals.py")], LOGS_DIR / "gate_r4_transversals.log")
    trans_path = BUILD_DIR / "transversal_tomography.json"
    trans_data = json.loads(trans_path.read_text(encoding="utf-8")) if trans_path.exists() else {}
    unsep_total = int(trans_data.get("unseparated_pairs_total", -1))
    trans_ok = (trans_rc == 0) and (unsep_total == 0)

    overfull_total = sum(int(p.get("overfull_boxes", 0)) for p in pdfs.values()) if pdfs else -1
    pdf_overfull_ok = bool(pdfs) and overfull_total == 0

    capsule_lines = len(AI_CAPSULE_SCRIPT.read_text(encoding="utf-8").splitlines()) if AI_CAPSULE_SCRIPT.exists() else 9999
    capsule_ok = ai_capsule_ok and (capsule_lines <= MAX_CAPSULE_LINES)

    ok = unused_ok and trans_ok and pdf_overfull_ok and capsule_ok
    report = {
        "schema": "vol3.redteam_r4_obligation_sieve.v1",
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "ok": ok,
        "unused_structure_projections": unused_proj,
        "unused_ok": unused_ok,
        "grid_count": int(trans_data.get("grid_count", 0)),
        "unseparated_pairs": unsep_total,
        "transversals_ok": trans_ok,
        "overfull_boxes": overfull_total,
        "pdf_overfull_ok": pdf_overfull_ok,
        "ai_capsule_ok": ai_capsule_ok,
        "ai_capsule_script_lines": capsule_lines,
        "ai_capsule_line_ceiling": MAX_CAPSULE_LINES,
    }
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    (LOGS_DIR / "redteam_r4_obligation_sieve.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return ok, report


def check_published_endpoint_links(manifest: dict[str, Any]) -> tuple[bool, list[str], list[dict[str, str]]]:
    gh_pages_dir = BUILD_DIR / "gh_pages"
    base_url = str(manifest.get("pages_base_url") or "").strip().rstrip("/")
    if not base_url:
        return False, [], [{"source": "manifest.toml", "url": "", "reason": "MISSING_PAGES_BASE_URL"}]
    url_re = re.compile(re.escape(base_url) + r"(?:/([^\s\)\]>\"'`,;]*))?")
    checked_urls: set[str] = set()
    dead_links: list[dict[str, str]] = []
    for doc_name in ("README.md", "PROCESS.md", "ROADMAP.md"):
        doc_path = REPO_ROOT / doc_name
        if not doc_path.exists():
            dead_links.append({"source": doc_name, "url": "", "reason": "MISSING_DOC"})
            continue
        for m in url_re.finditer(doc_path.read_text(encoding="utf-8")):
            rel = (m.group(1) or "").split("#", 1)[0].split("?", 1)[0].strip().lstrip("/")
            full_url = f"{base_url}/{rel}" if rel else f"{base_url}/"
            checked_urls.add(full_url)
            rel_path = Path(rel) if rel else Path("index.html")
            if rel_path.is_absolute() or ".." in rel_path.parts:
                dead_links.append({"source": doc_name, "url": full_url, "reason": "UNSAFE_REL_PATH"})
            elif not (gh_pages_dir / rel_path).is_file():
                dead_links.append({"source": doc_name, "url": full_url, "reason": f"MISSING_FILE({rel_path})"})
    con = duckdb.connect(str(BUILD_DIR / "vol3.duckdb"), read_only=True)
    gh_rows = con.execute("SELECT node_id, published_paths_json FROM pub_targets WHERE channel = 'gh_pages' ORDER BY node_id").fetchall()
    con.close()
    for pid, pjson in gh_rows:
        for rp in json.loads(pjson):
            rel = str(rp).strip().lstrip("/")
            if not (gh_pages_dir / rel).is_file():
                dead_links.append({"source": pid, "url": f"{base_url}/{rel}", "reason": f"MISSING_PUBLISHED_PATH({rel})"})
            if (pid.startswith("pub:pdf:") or rel.endswith(".svg")) and f"{base_url}/{rel}" not in checked_urls:
                dead_links.append({"source": "README.md", "url": f"{base_url}/{rel}", "reason": f"UNLINKED_FROM_README({pid})"})
    return (len(checked_urls) > 0 and len(dead_links) == 0), sorted(checked_urls), dead_links


def run_mathlib_build_and_audit() -> tuple[bool, list[dict[str, Any]], dict[str, Any] | None, dict[str, Any] | None]:
    rc_build, out_build = run_logged(
        [LAKE_BIN, "--dir", str(MATHLIB_VOL3_DIR), "build", "HomotopyCRM", "audit_env"],
        LOGS_DIR / "lake_build.log",
    )
    mapped_diags = parse_and_map_lean_diagnostics(out_build)
    if rc_build != 0:
        return False, mapped_diags, None, None

    audit_manifest = str((BUILD_DIR / "audit_nodes_manifest.json").resolve())
    tomo_path = LOGS_DIR / "tomography_report.json"
    rc_audit, out_audit = run_logged(
        [LAKE_BIN, "--quiet", "--dir", str(MATHLIB_VOL3_DIR), "exe", "audit_env", audit_manifest, "--tomography", str(tomo_path.resolve())],
        LOGS_DIR / "audit_env.raw.log",
    )
    audit_json: dict[str, Any] | None = None
    jstart = out_audit.find("{")
    if jstart >= 0:
        try:
            parsed, _ = json.JSONDecoder().raw_decode(out_audit[jstart:])
            if isinstance(parsed, dict):
                audit_json = parsed
                (LOGS_DIR / "audit_env.json").write_text(json.dumps(audit_json, indent=2) + "\n", encoding="utf-8")
        except json.JSONDecodeError:
            pass
    if audit_json is None:
        (LOGS_DIR / "audit_env.json").write_text(out_audit, encoding="utf-8")
    tomo_json = json.loads(tomo_path.read_text(encoding="utf-8")) if tomo_path.exists() else None
    audit_ok = (rc_audit == 0) and bool(audit_json and audit_json.get("ok") and audit_json.get("gate_r2_ok"))
    return audit_ok, mapped_diags, audit_json, tomo_json


def compile_pdf(stem: str, tex_map_name: str | None = None, run_index: bool = False, require_zero_overfull: bool = False) -> dict[str, Any]:
    env = os.environ.copy()
    env["TEXINPUTS"] = f".:{REPO_ROOT / 'tex'}:{REPO_ROOT}:"
    env["BIBINPUTS"] = f".:{REPO_ROOT}:"

    def _pdflatex(pass_no: int) -> tuple[int, str]:
        return run_logged(["pdflatex", "-interaction=nonstopmode", "-file-line-error", f"{stem}.tex"], LOGS_DIR / f"tex_{stem}_pass{pass_no}.log", cwd=BUILD_TEX_DIR, env=env)

    def _makeindex() -> tuple[int, str]:
        return run_logged(["makeindex", f"{stem}.idx"], LOGS_DIR / f"makeindex_{stem}.log", cwd=BUILD_TEX_DIR, env=env)

    rc1, _ = _pdflatex(1)
    rc_bib, bib_out = run_logged(["bibtex", stem], LOGS_DIR / f"bibtex_{stem}.log", cwd=BUILD_TEX_DIR, env=env)
    idx_rc, idx_out = (0, "")
    if run_index and (BUILD_TEX_DIR / f"{stem}.idx").exists():
        idx_rc, idx_out = _makeindex()
    rc2, _ = _pdflatex(2)
    if run_index and (BUILD_TEX_DIR / f"{stem}.idx").exists():
        idx_rc, idx_out = _makeindex()
    rc3, log3 = _pdflatex(3)

    idx_acc, idx_rej = 0, 0
    if run_index:
        m_idx = MAKEINDEX_SUMMARY_RE.search(idx_out)
        if m_idx:
            idx_acc, idx_rej = int(m_idx.group(1)), int(m_idx.group(2))
        else:
            idx_rej = -1
    idx_ok = (not run_index) or (idx_rc == 0 and idx_rej == 0 and idx_acc > 0)

    pdf_path = BUILD_TEX_DIR / f"{stem}.pdf"
    diagnostics: list[dict[str, Any]] = []
    overfull_lines: list[str] = []
    for line in log3.splitlines():
        if OVERFULL_RE.search(line):
            overfull_lines.append(line.strip())
        if m := TEX_ERROR_RE.match(line):
            fn, ln_s, msg = m.groups()
            diagnostics.append({"file": fn, "line": int(ln_s), "message": msg, "node_id": resolve_tex_error(tex_map_name, int(ln_s)) if tex_map_name else None})
        elif any(pat in line for pat in TEX_BAD_PATTERNS):
            if any(p in line for p in ("There were undefined references", "There were undefined citations", "LaTeX Warning: Reference", "LaTeX Warning: Citation")) or line.startswith("! "):
                diagnostics.append({"file": f"{stem}.log", "line": 0, "message": line.strip(), "node_id": None})
    bib_warnings = [ln for ln in bib_out.splitlines() if "Warning--" in ln or "I found no" in ln or "I couldn't" in ln]
    has_undef = ("There were undefined references" in log3) or ("There were undefined citations" in log3)
    overfull_ok = (len(overfull_lines) == 0) if require_zero_overfull else True
    passed = rc1 == 0 and rc_bib == 0 and rc2 == 0 and rc3 == 0 and idx_ok and overfull_ok and pdf_path.exists() and not has_undef and not bib_warnings and not any(d["line"] > 0 for d in diagnostics)
    return {
        "stem": stem, "pdf": str(pdf_path.relative_to(REPO_ROOT)), "passed": passed,
        "bibtex_warnings": bib_warnings, "has_undefined_refs": has_undef,
        "makeindex_ok": idx_ok, "makeindex_accepted": idx_acc, "makeindex_rejected": idx_rej,
        "overfull_boxes": len(overfull_lines), "overfull_details": overfull_lines[:25], "diagnostics": diagnostics,
    }


def write_sync_digest(compile_report: dict[str, Any], gate_report: dict[str, Any]) -> None:
    manifest = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    tainted = compile_report["tainted_nodes"]
    wi_c = compile_report.get("work_item_counts", {})
    audit_nodes = {n["id"]: n for n in (gate_report.get("audit_env") or {}).get("nodes", [])}
    pdfs = gate_report.get("pdfs", {})
    lines = [
        f"[STATE: Vol III | {manifest['phase']} | Active slice: {manifest['active_slice']} | Tainted nodes: {len(tainted)}]",
        "",
        f"- **Updated:** {dt.datetime.now(dt.timezone.utc).isoformat()}",
        f"- **Working Title (Unlocked):** {manifest['working_title']} — *{manifest['working_subtitle']}* (`v{manifest['version']}`)",
        f"- **Dual Upstream Fence:** `{'PASS' if gate_report.get('fence_ok') else 'FAIL'}` (Vol I `{manifest['vol1_pinned_head']}`, Vol II `{manifest['vol2_pinned_head']}`)",
        f"- **Network Graph (`build/vol3.duckdb`):** {compile_report['node_count']} nodes ({compile_report['core_node_count']} core, {compile_report['work_item_count']} work_item, {compile_report['pub_target_count']} pub_target), {compile_report['edge_count']} edges; cycles={compile_report['total_cycles']}; ext_in_violations={len(compile_report['external_indegree_violations'])}; honesty_violations={len(compile_report['honesty_violations'])}; decls={compile_report['decl_ownership_count']}",
        f"- **Taint Summary (Core):** CLEAN={len(compile_report['clean_nodes'])}, BODY_DIRTY={len(compile_report['body_dirty_nodes'])}, GROUNDING_DIRTY={len(compile_report['grounding_dirty_nodes'])}, TAINTED={len(tainted)}",
        f"- **Project Plan (10 Slices):** VERIFIED={wi_c.get('VERIFIED', 0)}, ACTIVE={wi_c.get('ACTIVE', 0)}, PLANNED={wi_c.get('PLANNED', 0)}",
        f"- **Publication Sinks (`pub_targets`):** CLEAN={len(compile_report['pub_clean_nodes'])}, ARTIFACT_DIRTY={len(compile_report['pub_dirty_nodes'])}, TAINTED={len(compile_report['pub_tainted_nodes'])}",
        f"- **Red-Teaming Gates (`WO-006`):** R1=`{'PASS' if gate_report.get('gate_r1_ok') else 'FAIL'}` R2=`{'PASS' if gate_report.get('gate_r2_ok') else 'FAIL'}` R3=`{'PASS' if gate_report.get('gate_r3_ok') else 'FAIL'}` R4=`{'PASS' if gate_report.get('gate_r4_ok') else 'FAIL'}`",
        "",
        "## Node Verification Matrix",
    ]
    for nid, info in sorted(compile_report["nodes"].items()):
        if info["kind"] in ("work_item", "pub_target"):
            continue
        an = audit_nodes.get(nid)
        extra = f"stratum={an['computed_stratum']} axioms={an['actual_axioms']} r2={an.get('gate_r2_ok')}" if an else f"stratum={info['stratum']}"
        lines.append(f"- `{nid}` (`{info['kind']}`, `{info['cohort']}`, `{info['taint_status']}`): spec=`{info['spec_hash'][:8]}` body=`{info['body_hash'][:8]}` grounding=`{info['grounding_hash'][:8]}` {extra}")
    lines.extend(["", "## Royal Octavo PDF Artifacts"])
    for _, pinfo in pdfs.items():
        idx_s = f", idx={pinfo.get('makeindex_accepted',0)}/{pinfo.get('makeindex_rejected',0)}" if pinfo.get("stem") == "crm_vol3_monograph" else ""
        lines.append(f"- `{pinfo['pdf']}`: `{'PASS' if pinfo['passed'] else 'FAIL'}` (undef_refs={pinfo['has_undefined_refs']}, bib_warns={len(pinfo['bibtex_warnings'])}, overfull={pinfo.get('overfull_boxes',0)}{idx_s})")
    lines.extend([
        "", "## Public Surfaces & Hygiene",
        f"- **Front-Door Docs (`emit_public_docs.py --check`):** `{'PASS' if gate_report.get('docs_fresh_ok') else 'FAIL'}`",
        f"- **Yoneda AI Capsule (`emit_ai_capsule.py --check`):** `{'PASS' if gate_report.get('ai_capsule_ok') else 'FAIL'}`",
        f"- **Dead-Link Gate (`build/gh_pages/`):** `{'PASS' if gate_report.get('published_endpoint_links_ok') else 'FAIL'}` ({len(gate_report.get('published_endpoint_urls', []))} URLs, {len(gate_report.get('published_dead_links', []))} dead)",
    ])
    (BUILD_DIR / "VOL3_SYNC_DIGEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _core_locks_match(existing: dict[str, Any], new: dict[str, Any]) -> bool:
    if set(existing) != set(new):
        return False
    return all(all(existing[k].get(f) == new[k].get(f) for f in ("spec_hash", "body_hash", "grounding_hash", "stratum", "actual_axioms", "passed")) for k in new)


def main() -> int:
    ap = argparse.ArgumentParser(description="Volume III Verification Gatekeeper (Gates R1-R4).")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--strict-spec", action="store_true", help="Enforce Gate R3 basis_change_ledger.toml check on locked spec_hash diffs.")
    ap.add_argument("--publish", action="store_true")
    args = ap.parse_args()

    compile_report = compile_network()
    if not compile_report["structural_ok"]:
        sys.stderr.write("GATEKEEPER_FAIL: compile_network reported structural/honesty/R2 violations.\n")
        return 1

    # Gate R3 runs early so POISSON_BULGE_DETECTED aborts immediately under --strict-spec / --publish
    r3_enforce = args.strict_spec or args.publish
    r3_ok, r3_report = run_gate_r3_poisson_lock(compile_report, enforce=r3_enforce)
    if not r3_ok:
        sys.stderr.write(f"POISSON_BULGE_DETECTED: {json.dumps(r3_report['bulges'])}\n")
        return 1

    if args.publish and (compile_report["tainted_nodes"] or compile_report["pub_tainted_nodes"] or compile_report["prose_lock_mismatches"]):
        sys.stderr.write(f"PUBLISH_BLOCKED: tainted={compile_report['tainted_nodes']} pub_tainted={compile_report['pub_tainted_nodes']}\n")
        return 1

    r1_ok, r1_report = run_gate_r1_forgetful_diff(compile_report)
    emit_all()
    lean_ok, lean_diags, audit_json, tomo_json = run_mathlib_build_and_audit()
    r2_ok = bool(audit_json and audit_json.get("gate_r2_ok")) and len(compile_report["r2_violations"]) == 0
    fence_rc, _ = run_logged([sys.executable, str(REPO_ROOT / "scripts" / "fence_check.py"), "--verify"], LOGS_DIR / "gate_fence_verify.log")
    fence_ok = fence_rc == 0
    docs_fresh_ok, docs_stale = check_docs_fresh()
    ai_rc, _ = run_logged([sys.executable, str(AI_CAPSULE_SCRIPT), "--check"], LOGS_DIR / "gate_ai_capsule_check.log")
    ai_capsule_ok = ai_rc == 0
    manifest_cfg = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    links_ok, checked_urls, dead_links = check_published_endpoint_links(manifest_cfg)

    if args.check_only:
        r4_ok, r4_report = run_gate_r4_obligation_sieve(tomo_json, {}, ai_capsule_ok)
        ok = compile_report["structural_ok"] and fence_ok and lean_ok and r1_ok and r2_ok and r3_ok and docs_fresh_ok and ai_capsule_ok and not compile_report["tainted_nodes"] and not compile_report["pub_tainted_nodes"]
        print(f"GATEKEEPER_CHECK_ONLY ok={ok} r1={r1_ok} r2={r2_ok} r3={r3_ok} r4_partial={r4_ok} lean={lean_ok} fence={fence_ok} docs={docs_fresh_ok} ai={ai_capsule_ok}")
        return 0 if ok else 1

    # Full / Publish: emit & compile all 4 Royal Octavo PDFs
    manifest, guardrails, nodes_meta, symbols, receipts = load_context()
    emit_monograph(manifest, guardrails, nodes_meta, symbols)
    emit_claims_ledger(manifest, guardrails, nodes_meta, receipts, audit_json)
    pdfs: dict[str, Any] = {
        "crm_vol3_monograph": compile_pdf("crm_vol3_monograph", "monograph.tex.map.json", run_index=True, require_zero_overfull=True),
        "crm_vol3_claims_ledger": compile_pdf("crm_vol3_claims_ledger", None, run_index=False, require_zero_overfull=True),
    }
    for pack_tid, pack_cfg in COURSE_PACKS.items():
        emit_course_pack(pack_tid)
        stem = pack_cfg["stem"]
        pdfs[stem] = compile_pdf(stem, f"{stem}.tex.map.json", run_index=False, require_zero_overfull=True)
    all_pdfs_ok = all(p["passed"] for p in pdfs.values())
    r4_ok, r4_report = run_gate_r4_obligation_sieve(tomo_json, pdfs, ai_capsule_ok)

    audit_by_id = {n["id"]: n for n in (audit_json or {}).get("nodes", [])}
    prose_mm_consumers = {m["consumer_id"] for m in compile_report["prose_lock_mismatches"]}
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    new_lock_nodes: dict[str, Any] = {}
    for nid, info in sorted(compile_report["nodes"].items()):
        if info["kind"] in ("work_item", "pub_target") or nid in prose_mm_consumers or not all_pdfs_ok:
            continue
        if info["formal_pkg"] == "mathlib_vol3":
            arec = audit_by_id.get(nid, {})
            if not (lean_ok and r2_ok and arec.get("passed")):
                continue
            new_lock_nodes[nid] = {
                "spec_hash": info["spec_hash"], "body_hash": info["body_hash"], "grounding_hash": info["grounding_hash"],
                "stratum": arec["computed_stratum"], "actual_axioms": arec["actual_axioms"],
                "verified_at_utc": now_iso, "passed": True,
            }
        else:
            new_lock_nodes[nid] = {
                "spec_hash": info["spec_hash"], "body_hash": info["body_hash"], "grounding_hash": info["grounding_hash"],
                "stratum": info["stratum"], "actual_axioms": [], "verified_at_utc": now_iso, "passed": True,
            }

    existing_lock = json.loads(LOCK_PATH.read_text(encoding="utf-8")) if LOCK_PATH.exists() else {}
    if compile_report["structural_ok"] and fence_ok and lean_ok and r1_ok and r2_ok and r3_ok and all_pdfs_ok and new_lock_nodes and not _core_locks_match(existing_lock.get("nodes", {}), new_lock_nodes):
        LOCK_PATH.write_text(json.dumps({"schema": "vol3.verification_lock.v1", "updated_at_utc": now_iso, "nodes": new_lock_nodes}, indent=2) + "\n", encoding="utf-8")

    # Recompile DuckDB and claims ledger cleanly under locked core state
    compile_report = compile_network()
    manifest, guardrails, nodes_meta, symbols, receipts = load_context()
    emit_claims_ledger(manifest, guardrails, nodes_meta, receipts, audit_json)
    pdfs["crm_vol3_claims_ledger"] = compile_pdf("crm_vol3_claims_ledger", None, run_index=False, require_zero_overfull=True)
    all_pdfs_ok = all(p["passed"] for p in pdfs.values())
    r4_ok, r4_report = run_gate_r4_obligation_sieve(tomo_json, pdfs, ai_capsule_ok)

    core_ok = (
        compile_report["structural_ok"] and fence_ok and lean_ok and r1_ok and r2_ok and r3_ok and r4_ok
        and all_pdfs_ok and docs_fresh_ok and ai_capsule_ok
        and (links_ok if args.publish else True)
        and not compile_report["tainted_nodes"] and not compile_report["body_dirty_nodes"]
        and not compile_report["grounding_dirty_nodes"] and not compile_report["pub_tainted_nodes"]
    )
    if core_ok:
        pub_lock_full = json.loads(PUB_LOCK_PATH.read_text(encoding="utf-8")) if PUB_LOCK_PATH.exists() else {}
        pub_lock_full.setdefault("schema", "vol3.publication_lock.v1")
        pub_lock_full["updated_at_utc"] = now_iso
        pub_lock_full.setdefault("github_repo", manifest_cfg["github_repo"])
        pub_lock_full["pages_url"] = manifest_cfg["pages_url"]
        pub_lock_full.setdefault("lean_export_commit", "")
        pub_lock_full.setdefault("milestones", {})
        pub_lock_full.setdefault("issues", {})
        pub_lock_full["pub_targets"] = {
            pid: {
                "cone_hash": pi["cone_hash"], "channel": pi["channel"], "sensitivity": pi["sensitivity"],
                "outputs": pi["outputs"], "published_paths": pi["published_paths"], "locked_at_utc": now_iso,
            }
            for pid, pi in sorted(compile_report["pub_targets"].items())
        }
        PUB_LOCK_PATH.write_text(json.dumps(pub_lock_full, indent=2) + "\n", encoding="utf-8")
        compile_report = compile_network()

    overall_ok = core_ok and not compile_report["pub_tainted_nodes"] and not compile_report["pub_dirty_nodes"]
    gate_report = {
        "mode": "publish" if args.publish else ("strict_spec" if args.strict_spec else "full"),
        "timestamp_utc": now_iso, "overall_ok": overall_ok,
        "structural_ok": compile_report["structural_ok"],
        "honesty_violations": compile_report["honesty_violations"],
        "external_indegree_violations": compile_report["external_indegree_violations"],
        "pub_outdegree_violations": compile_report["pub_outdegree_violations"],
        "decl_ownership_count": compile_report["decl_ownership_count"],
        "fence_ok": fence_ok, "lean_and_audit_ok": lean_ok, "lean_diagnostics": lean_diags,
        "audit_env": audit_json, "tomography": tomo_json,
        "gate_r1_ok": r1_ok, "gate_r1": r1_report,
        "gate_r2_ok": r2_ok,
        "gate_r3_ok": r3_ok, "gate_r3": r3_report,
        "gate_r4_ok": r4_ok, "gate_r4": r4_report,
        "docs_fresh_ok": docs_fresh_ok, "docs_stale": docs_stale,
        "ai_capsule_ok": ai_capsule_ok,
        "published_endpoint_links_ok": links_ok,
        "published_endpoint_urls": checked_urls,
        "published_dead_links": dead_links,
        "pdfs": pdfs,
        "tainted_nodes": compile_report["tainted_nodes"],
        "body_dirty_nodes": compile_report["body_dirty_nodes"],
        "grounding_dirty_nodes": compile_report["grounding_dirty_nodes"],
        "clean_nodes": compile_report["clean_nodes"],
        "work_items": compile_report["work_items"],
        "work_item_counts": compile_report["work_item_counts"],
        "pub_targets": compile_report["pub_targets"],
        "pub_tainted_nodes": compile_report["pub_tainted_nodes"],
        "pub_dirty_nodes": compile_report["pub_dirty_nodes"],
        "pub_clean_nodes": compile_report["pub_clean_nodes"],
    }
    (LOGS_DIR / "gatekeeper_report.json").write_text(json.dumps(gate_report, indent=2) + "\n", encoding="utf-8")
    write_sync_digest(compile_report, gate_report)
    print(
        f"GATEKEEPER_{'PUBLISH' if args.publish else 'FULL'} ok={overall_ok} "
        f"r1={r1_ok} r2={r2_ok} r3={r3_ok} r4={r4_ok} "
        f"tainted={len(compile_report['tainted_nodes'])} body_dirty={len(compile_report['body_dirty_nodes'])} "
        f"grounding_dirty={len(compile_report['grounding_dirty_nodes'])} clean={len(compile_report['clean_nodes'])} "
        f"pub_clean={len(compile_report['pub_clean_nodes'])} pub_dirty={len(compile_report['pub_dirty_nodes'])} "
        f"pub_tainted={len(compile_report['pub_tainted_nodes'])} docs={docs_fresh_ok} ai={ai_capsule_ok} "
        f"links={links_ok} pdfs_ok={all_pdfs_ok}"
    )
    return 0 if overall_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

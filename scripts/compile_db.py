#!/usr/bin/env python3
"""DuckDB 5-fiber network compiler, hash calculator, honesty/Gate R2 enforcer, and taint engine (Vol III)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
NODES_DIR = REPO_ROOT / "nodes"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
GUARDRAILS_PATH = REPO_ROOT / "manifest" / "guardrails.toml"
BIB_PATH = REPO_ROOT / "references_vol3.bib"
LOCK_PATH = REPO_ROOT / "manifest" / "verification_lock.json"
PUB_LOCK_PATH = REPO_ROOT / "manifest" / "publication_lock.json"
DB_PATH = REPO_ROOT / "build" / "vol3.duckdb"
REPORT_PATH = REPO_ROOT / "build" / "compile_report.json"
AUDIT_MANIFEST_PATH = REPO_ROOT / "build" / "audit_nodes_manifest.json"

SYM_RE = re.compile(r"\{\{sym:([A-Za-z0-9_.:-]+)\}\}")
REF_RE = re.compile(r"\{\{ref:([A-Za-z0-9_.:-]+)\}\}")
CITE_RE = re.compile(r"\\cite(?:\[[^\]]*\])?\{([^}]+)\}")
BIB_ENTRY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
LOCATOR_RE = re.compile(
    r"(Thm\.|Theorem|Prop\.|Proposition|Lem\.|Lemma|Cor\.|Corollary|"
    r"Def\.|Definition|Ex\.|Example|Rem\.|Remark|Ch\.|Chapter|Sec\.|§|\\S|pp?\.|Exp\.|Table|Fig\.|arXiv)",
    re.IGNORECASE,
)
BANNED_CUE_RE = re.compile(
    r"\b(?:clearly|obviously|seamlessly|interestingly|in\s+this\s+section|as\s+shown\s+above)\b",
    re.IGNORECASE,
)

FIBERS = ("logical_dep", "lean_dep", "prose_paraphrase", "notation", "curriculum")
COHORT_I_KINDS = ("theorem", "proposition", "lemma", "corollary", "counterexample")

VALID_KINDS = {
    "vol1_external", "vol2_external", "symbol", "definition",
    "theorem", "proposition", "lemma", "corollary", "counterexample",
    "remark", "conjecture", "principle", "problem", "inline_claim",
    "prose_block", "summary_table", "course_pack", "work_item", "pub_target",
}

VALID_PUB_CHANNELS = {"main_docs", "gh_pages", "lean_export", "gh_issues"}
VALID_PUB_SENSITIVITIES = {
    "spec_and_metrics", "spec_and_body", "spec_body_and_grounding",
    "lean_only", "plan_and_problems",
}
CORE_EXEMPT_GROUNDING_KINDS = ("symbol", "course_pack", "work_item", "pub_target")

CANONICAL_PRIMARY_CATEGORIES = {
    "Proved by Lean code", "English language proof in monograph",
    "External theorem", "Folklore", "Unfounded",
    "Authorial framework definition", "Standard definition",
    "Open problem", "Pinned Volume I contract", "Pinned Volume II contract",
    "Verified paraphrase container",
}

VALID_BLUEPRINT_TIERS = {"none", "lean_ok", "lean_witness"}

CANONICAL_CHAR_TYPES = {
    "Categorical Equivalence", "Duality", "Choice Calibration",
    "Conservation / Solvency", "Cohomological / Spectral Obstruction",
    "Torsion Obstruction", "Postnikov / Coinductive Completeness",
    "Model-Theoretic Amalgamation", "Topological Separation",
    "Inhabitation & Finiteness", "Homotopy Type / Classifying Space",
    "Counterexample / Disproof", "Framework Definition",
    "Metamathematical Principle", "Open Problem",
    "Quantitative Cut-Rank / Divisibility", "Integral Invariant Separation",
}

DEFAULT_SEQ_ORDER = {
    "vol1:def:residuum": 1,
    "vol2:thm:two-crm-nonprincipal-cocycle-and-baer-synthesis": 2,
    "sym:witness-quantale": 5,
    "ch01:prose:vol3-2crm-overture-roadmap": 8,
    "ch01:def:upper-set-residuum-quantale": 10,
    "ch01:thm:principality-iff-meet-closure-and-three-antichain": 20,
    "ch01:prop:medvedev-tagging-vs-untagged-subtopos-obstruction": 30,
    "ch01:claim:caramello-nakata-higuchi-pauly-principality-split": 40,
    "ch01:thm:atg-robust-cut-rank-divisibility-pincer": 50,
    "ch01:cex:rational-similarity-scotoma-vs-integral-smith": 60,
    "ch01:claim:atg-strassen-smith-quantitative-currency": 70,
    "ch01:tab:1crm-vs-2crm-and-atg-probe-ledger": 80,
}


def resolve_pin_bib_path(key: str, default_rel: str, fname: str) -> Path:
    manifest = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}
    raw = str(manifest.get(key, default_rel))
    p = Path(raw)
    root = p.resolve() if p.is_absolute() else (REPO_ROOT / p).resolve()
    return root / fname


def node_cohort(kind: str) -> str:
    if kind in COHORT_I_KINDS:
        return "Cohort I"
    if kind in ("definition", "remark", "conjecture", "principle", "problem", "vol1_external", "vol2_external", "symbol"):
        return "Cohort II"
    if kind == "inline_claim":
        return "Cohort III"
    if kind in ("prose_block", "summary_table"):
        return "Cohort IV"
    if kind == "work_item":
        return "Project Plan"
    if kind == "pub_target":
        return "Publication Sink"
    return "Course Pack"


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def parse_bib_keys(bib_path: Path) -> set[str]:
    if not bib_path.exists():
        return set()
    try:
        return set(BIB_ENTRY_RE.findall(bib_path.read_text(encoding="utf-8")))
    except OSError:
        return set()


def resolve_published_paths(pub: dict[str, Any]) -> list[str]:
    src = pub.get("published_paths_source")
    if src:
        src_path = REPO_ROOT / str(src)
        if src_path.exists():
            try:
                packs = json.loads(src_path.read_text(encoding="utf-8")).get("packs")
                if isinstance(packs, dict) and packs:
                    return sorted(
                        f"pdfs/{e['stem']}.pdf" for e in packs.values() if isinstance(e, dict) and e.get("stem")
                    )
            except (OSError, json.JSONDecodeError, TypeError):
                pass
        return [o.removeprefix("build/gh_pages/") for o in pub.get("outputs", []) if isinstance(o, str) and o.startswith("build/gh_pages/")]
    return [str(p) for p in pub.get("published_paths", [])]


def compute_node_hashes(node: dict[str, Any]) -> tuple[str, str]:
    spec_payload = node.get("spec", {})
    body_payload = node.get("body", {})
    if node["kind"] == "work_item":
        spec_core = {"id": node["id"], "kind": node["kind"], "axis": node["axis"], "plan": node.get("plan", {})}
        body_core = {"body": body_payload}
    elif node["kind"] == "pub_target":
        spec_core = {"id": node["id"], "kind": node["kind"], "axis": node["axis"], "pub": node.get("pub", {})}
        body_core = {"body": body_payload}
    else:
        spec_core = {
            "id": node["id"], "kind": node["kind"], "axis": node["axis"],
            "grounding_tier": node["grounding_tier"], "formal_pkg": node["formal_pkg"], "spec": spec_payload,
        }
        body_core = {"body": body_payload}
    sh = hashlib.sha256(b"VOL3_SPEC_V1\x00" + canonical_json(spec_core).encode("utf-8")).hexdigest()
    bh = hashlib.sha256(b"VOL3_BODY_V1\x00" + canonical_json(body_core).encode("utf-8")).hexdigest()
    return sh, bh


def compute_grounding_hash(node: dict[str, Any]) -> str:
    return hashlib.sha256(
        b"VOL3_GROUNDING_V1\x00" + canonical_json(node.get("grounding", {})).encode("utf-8")
    ).hexdigest()


def extract_texts_for_macros(node: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for section, keys in (("body", ("tex", "notes", "caption")), ("spec", ("statement", "notes", "contract"))):
        d = node.get(section, {})
        for k in keys:
            val = d.get(k)
            if isinstance(val, str):
                texts.append(val)
    return texts


def load_all_nodes() -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    seen_ids: dict[str, Path] = {}
    for path in sorted(NODES_DIR.rglob("*.toml")):
        if "matrices" in path.relative_to(NODES_DIR).parts:
            continue
        with path.open("rb") as fh:
            data = tomllib.load(fh)
        nid = data["id"]
        if nid in seen_ids:
            raise ValueError(f"Duplicate node id '{nid}' in {path} and {seen_ids[nid]}")
        seen_ids[nid] = path
        data["_file_path"] = str(path.relative_to(REPO_ROOT))
        nodes.append(data)
    return nodes


def load_incidence_grids() -> list[dict[str, Any]]:
    matrices_dir = NODES_DIR / "matrices"
    if not matrices_dir.exists():
        return []
    grids: list[dict[str, Any]] = []
    seen: set[str] = set()
    for path in sorted(matrices_dir.glob("*.toml")):
        with path.open("rb") as fh:
            data = tomllib.load(fh)
        gid = data["grid_id"]
        if gid in seen:
            raise ValueError(f"Duplicate incidence grid_id '{gid}' in {path}")
        seen.add(gid)
        data["_file_path"] = str(path.relative_to(REPO_ROOT))
        data["_grid_hash"] = hashlib.sha256(
            b"VOL3_GRID_V1\x00" + canonical_json({k: v for k, v in data.items() if not k.startswith("_")}).encode("utf-8")
        ).hexdigest()
        grids.append(data)
    return grids


def compute_tracked_lean_hashes() -> list[list[str]]:
    out: list[list[str]] = []
    for rel in (
        "lean-toolchain",
        "mathlib_vol3/lakefile.toml",
        "mathlib_vol3/lake-manifest.json",
        "mathlib_vol3/lean-toolchain",
        "mathlib_vol3/AuditEnv.lean",
        "mathlib_vol3/Tomography.lean",
        "mathlib_vol3/HomotopyCRM.lean",
    ):
        p = REPO_ROOT / rel
        if p.exists():
            out.append([rel, hashlib.sha256(p.read_bytes()).hexdigest()])
    return out


def compile_network() -> dict[str, Any]:
    raw_nodes = load_all_nodes()
    local_bib_keys = parse_bib_keys(BIB_PATH)
    all_bib_keys = (
        local_bib_keys
        | parse_bib_keys(resolve_pin_bib_path("vol1_pin_dir", "build/vol1_pin", "references.bib"))
        | parse_bib_keys(resolve_pin_bib_path("vol2_pin_dir", "build/vol2_pin", "references_vol2.bib"))
    )
    manifest = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {}
    guardrail_ids = (
        {g["id"] for g in tomllib.loads(GUARDRAILS_PATH.read_text(encoding="utf-8")).get("guardrail", [])}
        if GUARDRAILS_PATH.exists()
        else set()
    )
    lock_data = json.loads(LOCK_PATH.read_text(encoding="utf-8")).get("nodes", {}) if LOCK_PATH.exists() else {}
    pub_lock_full = json.loads(PUB_LOCK_PATH.read_text(encoding="utf-8")) if PUB_LOCK_PATH.exists() else {}
    pub_lock_targets = pub_lock_full.get("pub_targets", {})

    nodes_by_id: dict[str, dict[str, Any]] = {}
    symbols_map: dict[str, dict[str, str]] = {}
    unresolved_errors: list[str] = []
    honesty_violations: list[str] = []
    r2_violations: list[str] = []

    for node in raw_nodes:
        nid, kind = node["id"], node["kind"]
        if kind not in VALID_KINDS:
            unresolved_errors.append(f"INVALID_KIND: {nid} has unknown kind '{kind}'")
        sh, bh = compute_node_hashes(node)
        gh = compute_grounding_hash(node)
        node["_spec_hash"], node["_body_hash"], node["_grounding_hash"] = sh, bh, gh
        node["_seq_order"] = int(node.get("seq_order", DEFAULT_SEQ_ORDER.get(nid, 1000)))
        nodes_by_id[nid] = node
        if kind == "symbol":
            for sym in node.get("spec", {}).get("exports", []):
                key = sym["key"]
                if key in symbols_map:
                    raise ValueError(f"Duplicate symbol key '{key}'")
                symbols_map[key] = {
                    "macro_key": key, "symbol_node_id": nid,
                    "latex_macro": sym["latex"], "description": sym.get("description", ""),
                }

    edges: list[tuple[str, str, str, str]] = []
    for node in raw_nodes:
        nid = node["id"]
        edge_cfg = node.get("edges", {})
        for fiber in ("logical_dep", "lean_dep", "curriculum"):
            for prov in edge_cfg.get(fiber, []):
                if prov not in nodes_by_id:
                    unresolved_errors.append(f"UNRESOLVED_{fiber.upper()}: {nid} -> {prov}")
                else:
                    edges.append((prov, nid, fiber, "{}"))
        for pp in edge_cfg.get("prose_paraphrase", []):
            target = pp["target_id"]
            if target not in nodes_by_id:
                unresolved_errors.append(f"UNRESOLVED_PROSE_PARAPHRASE: {nid} -> {target}")
            else:
                edges.append((target, nid, "prose_paraphrase", canonical_json({
                    "locked_spec_hash": pp.get("locked_spec_hash", ""),
                    "scope_note": pp.get("scope_note", ""),
                })))
        seen_notation: set[str] = set()
        for text in extract_texts_for_macros(node):
            for sym_key in SYM_RE.findall(text):
                if sym_key not in symbols_map:
                    unresolved_errors.append(f"UNRESOLVED_SYM: {nid} references {{{{sym:{sym_key}}}}}")
                else:
                    prov = symbols_map[sym_key]["symbol_node_id"]
                    if prov != nid and prov not in seen_notation:
                        seen_notation.add(prov)
                        edges.append((prov, nid, "notation", canonical_json({"macro_key": sym_key})))
            for ref_id in REF_RE.findall(text):
                if ref_id not in nodes_by_id:
                    unresolved_errors.append(f"UNRESOLVED_REF: {nid} references {{{{ref:{ref_id}}}}}")
                elif ref_id != nid and ref_id not in seen_notation:
                    seen_notation.add(ref_id)
                    edges.append((ref_id, nid, "notation", canonical_json({"ref_id": ref_id})))
            for cite_group in CITE_RE.findall(text):
                for key in [k.strip() for k in cite_group.split(",") if k.strip()]:
                    if key not in local_bib_keys:
                        unresolved_errors.append(f"UNRESOLVED_BIBKEY: {nid} cites '{key}'")
        for key in node.get("cite_keys", []):
            if key not in local_bib_keys:
                unresolved_errors.append(f"UNRESOLVED_BIBKEY: {nid} cite_keys contains '{key}'")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    con.execute(SCHEMA_PATH.read_text(encoding="utf-8"))

    for srec in symbols_map.values():
        con.execute("INSERT INTO symbols VALUES (?, ?, ?, ?)", [
            srec["macro_key"], srec["symbol_node_id"], srec["latex_macro"], srec["description"]
        ])
    for grid in load_incidence_grids():
        con.execute("INSERT INTO incidence_grids VALUES (?, ?, ?, ?, ?, ?)", [
            grid["grid_id"], grid.get("title", grid["grid_id"]), grid.get("chapter", ""),
            grid["_file_path"], grid["_grid_hash"],
            canonical_json({k: v for k, v in grid.items() if not k.startswith("_")}),
        ])

    decl_owner_map: dict[str, str] = {}
    for node in raw_nodes:
        nid, kind = node["id"], node["kind"]
        spec = node.get("spec", {})
        if node["formal_pkg"] == "mathlib_vol3":
            mspec = spec.get("mathlib", {})
            module = mspec.get("module")
            decl_names = mspec.get("decl_names", [])
            expected_axioms = mspec.get("expected_axioms", [])
        else:
            module, decl_names, expected_axioms = None, [], []

        locked = lock_data.get(nid, {})
        con.execute("INSERT INTO nodes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            nid, kind, node["title"], str(node.get("chapter", "")), str(node.get("section", "")),
            node["_seq_order"], node["axis"], node["grounding_tier"], node["formal_pkg"],
            node.get("stratum", "none"), module, json.dumps(decl_names), json.dumps(sorted(expected_axioms)),
            None, node["_spec_hash"], node["_body_hash"], node["_grounding_hash"],
            "CLEAN", "", locked.get("spec_hash"), locked.get("body_hash"), locked.get("grounding_hash"),
            node["_file_path"], json.dumps({k: v for k, v in node.items() if not k.startswith("_")}),
        ])

        if node["formal_pkg"] == "mathlib_vol3":
            if not decl_names:
                honesty_violations.append(f"HONESTY_EMPTY_DECLS: {nid} has formal_pkg='mathlib_vol3' with empty decl_names")
            for d in decl_names:
                if d in decl_owner_map:
                    honesty_violations.append(f"DUPLICATE_DECL_OWNERSHIP: '{d}' claimed by '{decl_owner_map[d]}' and '{nid}'")
                else:
                    decl_owner_map[d] = nid
                    con.execute("INSERT INTO decl_ownership VALUES (?, ?, ?)", [d, nid, "lean_decl"])
            # Gate R2 static check on Cohort I formal nodes
            if kind in COHORT_I_KINDS:
                owned_spec = spec.get("owned_declarations")
                inh_decls = spec.get("inhabitation_decls")
                if not isinstance(owned_spec, list) or not owned_spec or sorted(owned_spec) != sorted(decl_names):
                    msg = f"GATE_R2_OWNED_DECLS_MISMATCH: {nid} spec.owned_declarations must match spec.mathlib.decl_names"
                    r2_violations.append(msg)
                    honesty_violations.append(msg)
                if not isinstance(inh_decls, list) or len(inh_decls) == 0:
                    msg = f"GATE_R2_MISSING_INHABITATION_WITNESS: Cohort I node {nid} requires non-empty spec.inhabitation_decls ending in _inhabited"
                    r2_violations.append(msg)
                    honesty_violations.append(msg)
                else:
                    for idecl in inh_decls:
                        if not isinstance(idecl, str) or not idecl.endswith("_inhabited") or idecl not in decl_names:
                            msg = f"GATE_R2_INVALID_INHABITATION_WITNESS: {nid} decl '{idecl}' must end in _inhabited and be owned in decl_names"
                            r2_violations.append(msg)
                            honesty_violations.append(msg)

        if kind == "work_item":
            plan = node.get("plan")
            if not isinstance(plan, dict):
                unresolved_errors.append(f"MISSING_PLAN: {nid} lacks [plan]")
            else:
                for req in ("milestone", "slice_code", "summary"):
                    if not isinstance(plan.get(req), str) or not plan[req].strip():
                        unresolved_errors.append(f"INVALID_PLAN: {nid} missing {req}")
                mnum = plan.get("milestone_num")
                if isinstance(mnum, bool) or not isinstance(mnum, int) or not (1 <= mnum <= 10):
                    unresolved_errors.append(f"INVALID_PLAN: {nid} milestone_num must be 1..10")
                for lst in ("target_modules", "deliverable_nodes", "guardrails"):
                    if not isinstance(plan.get(lst), list) or not all(isinstance(x, str) for x in plan[lst]):
                        unresolved_errors.append(f"INVALID_PLAN: {nid} {lst} must be string list")
                for gid in plan.get("guardrails", []):
                    if guardrail_ids and gid not in guardrail_ids:
                        unresolved_errors.append(f"INVALID_PLAN_GUARDRAIL: {nid} unknown guardrail '{gid}'")

        if kind == "pub_target":
            pub = node.get("pub")
            if not isinstance(pub, dict):
                unresolved_errors.append(f"MISSING_PUB: {nid} lacks [pub]")
            else:
                if pub.get("channel") not in VALID_PUB_CHANNELS:
                    unresolved_errors.append(f"INVALID_PUB_CHANNEL: {nid} has '{pub.get('channel')}'")
                if pub.get("sensitivity") not in VALID_PUB_SENSITIVITIES:
                    unresolved_errors.append(f"INVALID_PUB_SENSITIVITY: {nid} has '{pub.get('sensitivity')}'")
                outs = pub.get("outputs")
                if not isinstance(outs, list) or not outs or not all(isinstance(x, str) for x in outs):
                    unresolved_errors.append(f"INVALID_PUB_OUTPUTS: {nid} must be non-empty string list")

        if kind not in CORE_EXEMPT_GROUNDING_KINDS:
            cue = node.get("capsule", {}).get("geometric_cue") if isinstance(node.get("capsule"), dict) else None
            if not isinstance(cue, str) or not cue.strip():
                honesty_violations.append(f"HONESTY_MISSING_GEOMETRIC_CUE: {nid} requires non-empty [capsule].geometric_cue")
            else:
                wc = len(cue.strip().split())
                if not (1 <= wc <= 25):
                    honesty_violations.append(f"HONESTY_GEOMETRIC_CUE_WORD_COUNT: {nid} has {wc} words (must be 1..25)")
                if m_rhet := BANNED_CUE_RE.search(cue):
                    honesty_violations.append(f"HONESTY_GEOMETRIC_CUE_RHETORIC: {nid} contains banned phrase '{m_rhet.group(0)}'")
            g = node.get("grounding")
            if not isinstance(g, dict):
                honesty_violations.append(f"MISSING_GROUNDING: {nid} lacks [grounding]")
                continue
            pcat = g.get("primary_category", "")
            btier = g.get("blueprint_tier", "")
            ctypes = g.get("characterization_types", [])
            wscope = g.get("witness_scope", "")
            dpillars = g.get("dual_pillars", [])
            if pcat not in CANONICAL_PRIMARY_CATEGORIES:
                honesty_violations.append(f"INVALID_PRIMARY_CATEGORY: {nid} has '{pcat}'")
            if btier not in VALID_BLUEPRINT_TIERS:
                honesty_violations.append(f"INVALID_BLUEPRINT_TIER: {nid} has '{btier}'")
            if not isinstance(ctypes, list) or not ctypes or any(ct not in CANONICAL_CHAR_TYPES for ct in ctypes):
                honesty_violations.append(f"INVALID_CHARACTERIZATION_TYPES: {nid}")
            gtier, fpkg = node["grounding_tier"], node["formal_pkg"]
            if gtier == "lean_ok" and btier != "lean_ok":
                honesty_violations.append(f"HONESTY_BLUEPRINT_TIER: {nid}")
            if btier == "lean_witness" and not str(wscope).strip():
                honesty_violations.append(f"HONESTY_MISSING_WITNESS_SCOPE: {nid}")
            if btier in ("lean_ok", "lean_witness") and fpkg != "mathlib_vol3":
                honesty_violations.append(f"HONESTY_BLUEPRINT_PKG: {nid}")
            if pcat == "Proved by Lean code" and btier != "lean_ok":
                honesty_violations.append(f"HONESTY_CATEGORY_TIER: {nid}")
            ext_p = [p for p in dpillars if isinstance(p, dict) and p.get("kind") == "external_cite"]
            if (gtier in ("external_theorem", "folklore", "standard_def") or pcat in ("External theorem", "Folklore", "Standard definition")) and not ext_p:
                honesty_violations.append(f"HONESTY_MISSING_EXTERNAL_CITE: {nid}")
            for p in dpillars:
                if not isinstance(p, dict) or any(not isinstance(p.get(k), str) or not p.get(k, "").strip() for k in ("kind", "ref", "purpose")):
                    honesty_violations.append(f"INVALID_DUAL_PILLAR: {nid}")
                    continue
                if p.get("kind") == "external_cite":
                    if p["ref"] not in all_bib_keys:
                        honesty_violations.append(f"HONESTY_UNVERIFIED_CITE: {nid} ref '{p['ref']}' missing from .bib")
                    loc = p.get("locator", "")
                    if not isinstance(loc, str) or not LOCATOR_RE.search(loc):
                        honesty_violations.append(f"HONESTY_VACUOUS_LOCATOR: {nid} ref '{p['ref']}' loc '{loc}'")
            con.execute("INSERT INTO claim_groundings VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
                nid, node_cohort(kind), pcat, btier, json.dumps(ctypes), wscope, json.dumps(dpillars), node["_grounding_hash"]
            ])

    for src_id, dst_id, fiber, meta_json in edges:
        con.execute("INSERT INTO edges VALUES (?, ?, ?, ?)", [src_id, dst_id, fiber, meta_json])
    for nid, lrec in lock_data.items():
        if nid in nodes_by_id:
            con.execute("INSERT INTO verification_receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
                nid, lrec.get("spec_hash", ""), lrec.get("body_hash", ""), lrec.get("grounding_hash", ""),
                lrec.get("stratum", "none"), json.dumps(lrec.get("actual_axioms", [])),
                lrec.get("cert_sha256"), lrec.get("verified_at_utc", ""), bool(lrec.get("passed", False)),
            ])

    max_depth = len(raw_nodes) + 1
    cycles_by_fiber: dict[str, list[Any]] = {}
    for fiber in FIBERS:
        rows = con.execute("""
            WITH RECURSIVE walk(start_id, curr_id, path, has_cycle) AS (
              SELECT src_id, dst_id, [src_id, dst_id], (src_id = dst_id) FROM edges WHERE fiber = ?
              UNION ALL
              SELECT w.start_id, e.dst_id, list_append(w.path, e.dst_id),
                     (e.dst_id = w.start_id OR list_contains(w.path, e.dst_id))
              FROM walk w JOIN edges e ON w.curr_id = e.src_id AND e.fiber = ?
              WHERE NOT w.has_cycle AND len(w.path) < ?
            ) SELECT start_id, curr_id, path FROM walk WHERE has_cycle LIMIT 20
        """, [fiber, fiber, max_depth]).fetchall()
        cycles_by_fiber[fiber] = [list(r) for r in rows]

    union_cycles = con.execute("""
        WITH RECURSIVE unique_edges AS (SELECT DISTINCT src_id, dst_id FROM edges),
        walk(start_id, curr_id, path, has_cycle) AS (
          SELECT src_id, dst_id, [src_id, dst_id], (src_id = dst_id) FROM unique_edges
          UNION ALL
          SELECT w.start_id, e.dst_id, list_append(w.path, e.dst_id),
                 (e.dst_id = w.start_id OR list_contains(w.path, e.dst_id))
          FROM walk w JOIN unique_edges e ON w.curr_id = e.src_id
          WHERE NOT w.has_cycle AND len(w.path) < ?
        ) SELECT start_id, curr_id, path FROM walk WHERE has_cycle LIMIT 20
    """, [max_depth]).fetchall()
    cycles_by_fiber["structural_union"] = [list(r) for r in union_cycles]

    # Gate (b): external boundary nodes (vol1_external / vol2_external) in-degree == 0 on logical_dep/lean_dep
    external_indegree_violations = con.execute("""
        SELECT e.src_id, e.dst_id, e.fiber FROM edges e JOIN nodes n ON e.dst_id = n.id
        WHERE (n.kind IN ('vol1_external', 'vol2_external') OR n.grounding_tier IN ('pinned_vol1', 'pinned_vol2'))
          AND e.fiber IN ('logical_dep', 'lean_dep')
    """).fetchall()

    tcb_violations: list[Any] = []
    pub_outdegree_violations = con.execute("""
        SELECT e.src_id, e.dst_id, e.fiber, dst.kind FROM edges e
        JOIN nodes src ON e.src_id = src.id JOIN nodes dst ON e.dst_id = dst.id
        WHERE src.kind = 'pub_target' AND dst.kind <> 'pub_target'
    """).fetchall()

    quarantine_rows = con.execute("""
        WITH RECURSIVE reach(src_id, dst_id, depth) AS (
          SELECT e.src_id, e.dst_id, 1 FROM edges e WHERE e.fiber = 'logical_dep'
          UNION ALL
          SELECT r.src_id, e.dst_id, r.depth + 1 FROM reach r
          JOIN edges e ON r.dst_id = e.src_id AND e.fiber = 'logical_dep' WHERE r.depth < ?
        ) SELECT DISTINCT r.src_id, r.dst_id FROM reach r
        JOIN nodes src ON r.src_id = src.id JOIN nodes dst ON r.dst_id = dst.id
        LEFT JOIN claim_groundings gs ON gs.node_id = src.id
        LEFT JOIN claim_groundings gd ON gd.node_id = dst.id
        WHERE (src.grounding_tier IN ('unfounded_conjecture', 'open_problem') OR src.kind IN ('conjecture', 'problem') OR gs.primary_category IN ('Unfounded', 'Open problem'))
          AND (dst.grounding_tier IN ('lean_ok', 'prose_proof') OR gd.blueprint_tier = 'lean_ok' OR gd.primary_category IN ('Proved by Lean code', 'English language proof in monograph'))
    """, [max_depth]).fetchall()
    for q_src, q_dst in quarantine_rows:
        if not bool(nodes_by_id[q_dst].get("spec", {}).get("conditional_on_conjecture", False)):
            honesty_violations.append(f"HONESTY_CONJECTURE_QUARANTINE: {q_src} -> {q_dst}")

    orphan_cohort4 = con.execute("""
        SELECT n.id FROM nodes n WHERE n.kind IN ('prose_block', 'summary_table')
          AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.dst_id = n.id AND e.fiber = 'prose_paraphrase')
        ORDER BY n.id
    """).fetchall()
    for (oid,) in orphan_cohort4:
        honesty_violations.append(f"HONESTY_COHORT4_PARAPHRASE: {oid} has 0 incoming prose_paraphrase edges")

    core_nodes = [n for n in raw_nodes if n["kind"] not in ("work_item", "pub_target")]
    core_ids = {n["id"] for n in core_nodes}
    work_item_nodes = [n for n in raw_nodes if n["kind"] == "work_item"]
    pub_target_nodes = [n for n in raw_nodes if n["kind"] == "pub_target"]

    direct_taint: dict[str, list[str]] = {}
    pub_prose_mismatches: dict[str, list[str]] = {}
    prose_lock_mismatches: list[dict[str, str]] = []
    for node in core_nodes:
        nid = node["id"]
        lrec = lock_data.get(nid)
        if lrec is None or not lrec.get("passed", False):
            direct_taint.setdefault(nid, []).append("NO_VERIFIED_LOCK")
        elif lrec.get("spec_hash") != node["_spec_hash"]:
            direct_taint.setdefault(nid, []).append("SPEC_HASH_CHANGED")

    pp_rows = con.execute("""
        SELECT e.src_id, e.dst_id, e.metadata_json, src.spec_hash, dst.kind
        FROM edges e JOIN nodes src ON e.src_id = src.id JOIN nodes dst ON e.dst_id = dst.id
        WHERE e.fiber = 'prose_paraphrase'
    """).fetchall()
    for target_id, consumer_id, meta_raw, target_spec_hash, consumer_kind in pp_rows:
        locked_target_hash = json.loads(meta_raw).get("locked_spec_hash", "")
        if locked_target_hash != target_spec_hash:
            prose_lock_mismatches.append({
                "consumer_id": consumer_id, "target_id": target_id,
                "locked_spec_hash": locked_target_hash, "actual_spec_hash": target_spec_hash,
                "code": "PROSE_LOCK_MISMATCH",
            })
            if consumer_kind == "pub_target":
                pub_prose_mismatches.setdefault(consumer_id, []).append(f"PROSE_LOCK_MISMATCH({target_id})")
            else:
                direct_taint.setdefault(consumer_id, []).append(f"PROSE_LOCK_MISMATCH({target_id})")

    tainted_nodes: set[str] = set(direct_taint.keys())
    if tainted_nodes:
        ph = ",".join("?" for _ in tainted_nodes)
        cone_rows = con.execute(f"""
            WITH RECURSIVE taint_cone(id, depth) AS (
              SELECT id, 0 FROM nodes WHERE id IN ({ph})
              UNION ALL
              SELECT e.dst_id, tc.depth + 1 FROM taint_cone tc JOIN edges e ON tc.id = e.src_id WHERE tc.depth < ?
            ) SELECT DISTINCT id FROM taint_cone
        """, [*sorted(tainted_nodes), max_depth]).fetchall()
        tainted_nodes = {r[0] for r in cone_rows if r[0] in core_ids}

    body_dirty_nodes, grounding_dirty_nodes, clean_nodes = [], [], []
    node_statuses: dict[str, dict[str, Any]] = {}
    for node in sorted(core_nodes, key=lambda n: n["id"]):
        nid = node["id"]
        if nid in tainted_nodes:
            status, reason = "TAINTED", "; ".join(direct_taint.get(nid, ["UPSTREAM_TAINTED"]))
        else:
            lrec = lock_data.get(nid, {})
            if lrec.get("body_hash") != node["_body_hash"]:
                status, reason = "BODY_DIRTY", "BODY_HASH_CHANGED"
                body_dirty_nodes.append(nid)
            elif lrec.get("grounding_hash", "") != node["_grounding_hash"]:
                status, reason = "GROUNDING_DIRTY", "GROUNDING_HASH_CHANGED"
                grounding_dirty_nodes.append(nid)
            else:
                status, reason = "CLEAN", ""
                clean_nodes.append(nid)
        con.execute("UPDATE nodes SET taint_status = ?, taint_reason = ? WHERE id = ?", [status, reason, nid])
        node_statuses[nid] = {
            "id": nid, "kind": node["kind"], "cohort": node_cohort(node["kind"]),
            "formal_pkg": node["formal_pkg"], "stratum": node.get("stratum", "none"),
            "spec_hash": node["_spec_hash"], "body_hash": node["_body_hash"],
            "grounding_hash": node["_grounding_hash"], "taint_status": status, "taint_reason": reason,
        }

    # Evaluate work_items
    sorted_wi = sorted(work_item_nodes, key=lambda n: (n["_seq_order"], n["id"]))
    wi_eval, lowest_unverified = [], None
    for node in sorted_wi:
        delivs = node["plan"]["deliverable_nodes"]
        total = len(delivs)
        if total:
            ph = ",".join("?" for _ in delivs)
            rows = con.execute(
                f"SELECT id, taint_status FROM nodes WHERE id IN ({ph}) AND kind NOT IN ('work_item', 'pub_target')", delivs
            ).fetchall()
            ex_c, v_c = len(rows), sum(1 for _, ts in rows if ts == "CLEAN")
        else:
            ex_c, v_c = 0, 0
        is_ver = total > 0 and v_c == total
        if not is_ver and lowest_unverified is None:
            lowest_unverified = node["id"]
        wi_eval.append((node, ex_c, v_c, total, is_ver))

    work_items_report: dict[str, Any] = {}
    work_item_counts = {"VERIFIED": 0, "ACTIVE": 0, "PLANNED": 0}
    for node, ex_c, v_c, total, is_ver in wi_eval:
        nid, plan = node["id"], node["plan"]
        st = "VERIFIED" if is_ver else ("ACTIVE" if (nid == lowest_unverified or ex_c > 0) else "PLANNED")
        work_item_counts[st] += 1
        reason = f"{v_c}/{total} deliverables CLEAN"
        con.execute("INSERT INTO work_items VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            nid, plan["milestone"], int(plan["milestone_num"]), plan["slice_code"],
            json.dumps(plan["target_modules"]), json.dumps(plan["deliverable_nodes"]),
            json.dumps(plan["guardrails"]), plan["summary"], st, v_c, total,
        ])
        con.execute("UPDATE nodes SET taint_status = ?, taint_reason = ? WHERE id = ?", [st, reason, nid])
        work_items_report[nid] = {
            "id": nid, "seq_order": node["_seq_order"], "milestone": plan["milestone"],
            "milestone_num": int(plan["milestone_num"]), "slice_code": plan["slice_code"],
            "target_modules": plan["target_modules"], "deliverable_nodes": plan["deliverable_nodes"],
            "guardrails": plan["guardrails"], "summary": plan["summary"], "status": st,
            "verified_deliverables": v_c, "total_deliverables": total, "spec_hash": node["_spec_hash"],
        }
        node_statuses[nid] = {
            "id": nid, "kind": "work_item", "cohort": "Project Plan", "formal_pkg": "none", "stratum": "none",
            "spec_hash": node["_spec_hash"], "body_hash": node["_body_hash"],
            "grounding_hash": node["_grounding_hash"], "taint_status": st, "taint_reason": reason,
        }

    # Evaluate pub_targets
    manifest_meta = {k: manifest.get(k, "") for k in (
        "working_title", "working_subtitle", "title_locked", "version", "author", "location", "license",
        "lean_toolchain", "vol1_pinned_head", "vol1_concept_doi", "vol2_pinned_head", "vol2_concept_doi",
        "github_repo", "repo_url", "pages_base_url", "pages_url", "citation_date", "phase", "active_slice",
    )}
    issues_meta = pub_lock_full.get("issues", {})
    lean_hashes = compute_tracked_lean_hashes() if pub_target_nodes else []
    pub_resolved = {n["id"]: resolve_published_paths(n.get("pub", {})) for n in pub_target_nodes}
    pub_targets_report: dict[str, Any] = {}
    pub_tainted_nodes, pub_dirty_nodes, pub_clean_nodes = [], [], []

    for node in sorted(pub_target_nodes, key=lambda n: (n["_seq_order"], n["id"])):
        nid, pub = node["id"], node["pub"]
        channel, sensitivity, outputs = pub["channel"], pub["sensitivity"], pub["outputs"]
        ppaths = pub_resolved.get(nid, [])
        cone_sql = """
            WITH RECURSIVE cone(id, depth) AS (
              SELECT ?, 0 UNION ALL
              SELECT e.src_id, c.depth + 1 FROM cone c JOIN edges e ON e.dst_id = c.id {flt} WHERE c.depth < ?
            ) SELECT DISTINCT id FROM cone
        """.format(flt="AND e.fiber IN ('curriculum', 'logical_dep', 'lean_dep')" if nid == "pub:pdf:course-packs" else "")
        cone_ids = {r[0] for r in con.execute(cone_sql, [nid, max_depth]).fetchall()}

        if sensitivity == "spec_and_metrics":
            payload: dict[str, Any] = {
                "pub_spec_hash": node["_spec_hash"], "manifest": manifest_meta, "issues": issues_meta,
                "core_nodes": [list(r) for r in con.execute("SELECT id,kind,stratum,spec_hash,taint_status FROM nodes WHERE kind NOT IN ('work_item','pub_target') ORDER BY id").fetchall()],
                "work_items": [list(r) for r in con.execute("SELECT node_id,status,verified_deliverables,total_deliverables FROM work_items ORDER BY node_id").fetchall()],
            }
        elif sensitivity == "spec_and_body":
            if nid == "pub:pdf:course-packs":
                cin = sorted(cid for cid in cone_ids if cid in core_ids)
                srows = [list(r) for r in con.execute(f"SELECT id,kind,stratum,spec_hash,body_hash,taint_status FROM nodes WHERE id IN ({','.join('?' for _ in cin)}) ORDER BY id", cin).fetchall()] if cin else []
                payload = {"pub_spec_hash": node["_spec_hash"], "cone_nodes": srows}
            else:
                payload = {
                    "pub_spec_hash": node["_spec_hash"], "manifest": manifest_meta,
                    "core_nodes": [list(r) for r in con.execute("SELECT id,kind,stratum,spec_hash,body_hash,taint_status FROM nodes WHERE kind NOT IN ('work_item','pub_target') ORDER BY id").fetchall()],
                }
        elif sensitivity == "spec_body_and_grounding":
            payload = {
                "pub_spec_hash": node["_spec_hash"], "manifest": manifest_meta, "issues": issues_meta,
                "core_nodes": [list(r) for r in con.execute("SELECT id,kind,stratum,spec_hash,body_hash,grounding_hash,taint_status FROM nodes WHERE kind NOT IN ('work_item','pub_target') ORDER BY id").fetchall()],
                "work_items": [list(r) for r in con.execute("SELECT node_id,status,verified_deliverables,total_deliverables FROM work_items ORDER BY node_id").fetchall()],
                "edges": [list(r) for r in con.execute("SELECT src_id,dst_id,fiber,metadata_json FROM edges ORDER BY fiber,src_id,dst_id").fetchall()],
                "decl_ownership": [list(r) for r in con.execute("SELECT decl_or_cert,node_id,ownership_kind FROM decl_ownership ORDER BY decl_or_cert").fetchall()],
            }
        elif sensitivity == "lean_only":
            payload = {
                "pub_spec_hash": node["_spec_hash"],
                "formal_nodes": [list(r) for r in con.execute("SELECT id,formal_pkg,module,spec_hash,body_hash FROM nodes WHERE formal_pkg='mathlib_vol3' ORDER BY id").fetchall()],
                "tracked_lean_hashes": lean_hashes,
            }
        else:
            payload = {
                "pub_spec_hash": node["_spec_hash"],
                "work_items": [list(r) for r in con.execute("SELECT node_id,milestone,milestone_num,slice_code,status,verified_deliverables,total_deliverables,summary,deliverable_nodes_json FROM work_items ORDER BY node_id").fetchall()],
                "problems_and_tainted": [list(r) for r in con.execute("SELECT id,kind,title,spec_hash,taint_status FROM nodes WHERE kind IN ('problem','conjecture') OR (kind NOT IN ('work_item','pub_target') AND taint_status='TAINTED') ORDER BY id").fetchall()],
            }

        pub_provs = [
            {"id": r[0], "spec_hash": nodes_by_id[r[0]]["_spec_hash"], "published_paths": pub_resolved.get(r[0], [])}
            for r in con.execute("SELECT DISTINCT e.src_id FROM edges e JOIN nodes src ON e.src_id=src.id WHERE e.dst_id=? AND src.kind='pub_target' ORDER BY e.src_id", [nid]).fetchall()
        ]
        if pub_provs:
            payload["pub_providers"] = pub_provs

        cone_hash = hashlib.sha256(b"VOL3_PUB_CONE_V1\x00" + canonical_json(payload).encode("utf-8")).hexdigest()
        locked_ch = pub_lock_targets.get(nid, {}).get("cone_hash")
        in_cone_t = sorted(cid for cid in cone_ids if cid in tainted_nodes)
        if sensitivity in ("spec_and_metrics", "spec_body_and_grounding") or (sensitivity == "spec_and_body" and nid != "pub:pdf:course-packs"):
            up_t = sorted(set(in_cone_t) | tainted_nodes)
        elif sensitivity == "lean_only":
            up_t = sorted(set(in_cone_t) | {tid for tid in tainted_nodes if nodes_by_id[tid]["formal_pkg"] == "mathlib_vol3"})
        else:
            up_t = in_cone_t
        prov_t = [p["id"] for p in pub_provs if p["id"] in pub_prose_mismatches]
        if prov_t:
            up_t = sorted(set(up_t) | set(prov_t))

        if nid in pub_prose_mismatches:
            pst, preason = "TAINTED", "; ".join(pub_prose_mismatches[nid])
            pub_tainted_nodes.append(nid)
        elif up_t:
            pst, preason = "TAINTED", f"UPSTREAM_TAINTED({','.join(up_t[:3])})"
            pub_tainted_nodes.append(nid)
        elif locked_ch != cone_hash:
            pst, preason = "ARTIFACT_DIRTY", ("CONE_HASH_CHANGED" if locked_ch else "NO_PUBLICATION_LOCK")
            pub_dirty_nodes.append(nid)
        else:
            pst, preason = "CLEAN", ""
            pub_clean_nodes.append(nid)

        con.execute("INSERT INTO pub_targets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            nid, channel, sensitivity, json.dumps(outputs), json.dumps(ppaths), cone_hash, locked_ch, pst, preason
        ])
        con.execute("UPDATE nodes SET taint_status = ?, taint_reason = ? WHERE id = ?", [pst, preason, nid])
        pub_targets_report[nid] = {
            "id": nid, "title": node["title"], "channel": channel, "sensitivity": sensitivity,
            "outputs": outputs, "published_paths": ppaths, "cone_hash": cone_hash,
            "locked_cone_hash": locked_ch, "pub_status": pst, "pub_reason": preason, "spec_hash": node["_spec_hash"],
        }
        node_statuses[nid] = {
            "id": nid, "kind": "pub_target", "cohort": "Publication Sink", "formal_pkg": "none", "stratum": "none",
            "spec_hash": node["_spec_hash"], "body_hash": node["_body_hash"],
            "grounding_hash": node["_grounding_hash"], "taint_status": pst, "taint_reason": preason,
        }

    # Build audit_nodes_manifest.json including kind and inhabitation_decls for Gate R2
    audit_nodes: list[dict[str, Any]] = []
    for node in sorted(core_nodes, key=lambda n: n["id"]):
        if node["formal_pkg"] != "mathlib_vol3":
            continue
        nid = node["id"]
        anc_rows = con.execute("""
            WITH RECURSIVE anc(id, depth) AS (
              SELECT ?, 0 UNION ALL
              SELECT e.src_id, a.depth + 1 FROM anc a JOIN edges e ON e.dst_id = a.id AND e.fiber = 'lean_dep' WHERE a.depth < ?
            ) SELECT DISTINCT id FROM anc
        """, [nid, max_depth]).fetchall()
        spec = node.get("spec", {})
        mspec = spec.get("mathlib", {})
        audit_nodes.append({
            "id": nid,
            "kind": node["kind"],
            "formal_pkg": node["formal_pkg"],
            "stratum": node.get("stratum", "emerald"),
            "decl_names": mspec.get("decl_names", []),
            "expected_axioms": sorted(mspec.get("expected_axioms", [])),
            "allowed_ancestors": sorted({r[0] for r in anc_rows}),
            "inhabitation_decls": spec.get("inhabitation_decls", []),
        })
    AUDIT_MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_MANIFEST_PATH.write_text(json.dumps({"nodes": audit_nodes}, indent=2) + "\n", encoding="utf-8")

    total_cycles = sum(len(v) for v in cycles_by_fiber.values())
    structural_ok = (
        total_cycles == 0 and len(external_indegree_violations) == 0
        and len(tcb_violations) == 0 and len(pub_outdegree_violations) == 0
        and len(unresolved_errors) == 0 and len(honesty_violations) == 0
    )
    report = {
        "structural_ok": structural_ok,
        "node_count": len(raw_nodes), "core_node_count": len(core_nodes),
        "work_item_count": len(work_item_nodes), "pub_target_count": len(pub_target_nodes),
        "edge_count": len(edges), "decl_ownership_count": len(decl_owner_map),
        "cycles_by_fiber": cycles_by_fiber, "total_cycles": total_cycles,
        "external_indegree_violations": [list(r) for r in external_indegree_violations],
        "tcb_violations": tcb_violations,
        "pub_outdegree_violations": [list(r) for r in pub_outdegree_violations],
        "unresolved_errors": unresolved_errors,
        "honesty_violations": honesty_violations,
        "r2_violations": r2_violations,
        "prose_lock_mismatches": prose_lock_mismatches,
        "tainted_nodes": sorted(tainted_nodes), "body_dirty_nodes": sorted(body_dirty_nodes),
        "grounding_dirty_nodes": sorted(grounding_dirty_nodes), "clean_nodes": sorted(clean_nodes),
        "work_items": work_items_report, "work_item_counts": work_item_counts,
        "pub_targets": pub_targets_report, "pub_tainted_nodes": sorted(pub_tainted_nodes),
        "pub_dirty_nodes": sorted(pub_dirty_nodes), "pub_clean_nodes": sorted(pub_clean_nodes),
        "nodes": node_statuses,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    con.close()
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Compile Volume III 5-fiber DuckDB network.")
    parser.add_argument("--print-hashes", action="store_true", help="Print computed spec/body/grounding hashes.")
    args = parser.parse_args()
    report = compile_network()
    if args.print_hashes:
        for nid, info in report["nodes"].items():
            print(f"{nid}: spec={info['spec_hash']} body={info['body_hash']} grounding={info['grounding_hash']} status={info['taint_status']}")
    print(
        f"COMPILE_DB structural_ok={report['structural_ok']} nodes={report['node_count']} "
        f"core={report['core_node_count']} work_items={report['work_item_count']} "
        f"pub_targets={report['pub_target_count']} edges={report['edge_count']} "
        f"decls={report['decl_ownership_count']} cycles={report['total_cycles']} "
        f"ext_in_violations={len(report['external_indegree_violations'])} "
        f"tcb_violations={len(report['tcb_violations'])} "
        f"pub_out_violations={len(report['pub_outdegree_violations'])} "
        f"honesty_violations={len(report['honesty_violations'])} "
        f"r2_violations={len(report['r2_violations'])} "
        f"tainted={len(report['tainted_nodes'])} body_dirty={len(report['body_dirty_nodes'])} "
        f"grounding_dirty={len(report['grounding_dirty_nodes'])} clean={len(report['clean_nodes'])} "
        f"pub_clean={len(report['pub_clean_nodes'])} pub_dirty={len(report['pub_dirty_nodes'])} "
        f"pub_tainted={len(report['pub_tainted_nodes'])}"
    )
    if not report["structural_ok"]:
        sys.stderr.write(json.dumps(report, indent=2) + "\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

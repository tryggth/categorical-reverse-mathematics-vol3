#!/usr/bin/env python3
"""Deterministic front-door documentation generator & freshness checker (Volume III)."""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
GUARDRAILS_PATH = REPO_ROOT / "manifest" / "guardrails.toml"
PUB_LOCK_PATH = REPO_ROOT / "manifest" / "publication_lock.json"
DB_PATH = REPO_ROOT / "build" / "vol3.duckdb"

STATUS_BADGES = {"VERIFIED": "`VERIFIED`", "ACTIVE": "`ACTIVE`", "PLANNED": "`PLANNED`"}
STRATUM_LABELS = {
    "emerald": "Emerald (Axiom-Free)",
    "amber": "Amber (`propext` / `Quot.sound`)",
    "crimson": "Crimson (`Classical.choice`)",
    "none": "None (Prose / Symbol / Benchmark)",
}
NORTH_STARS_MD = [
    "1. **North Star I — Hilbert's Unpublished 24th Problem (1900):** Refuting uniqueness prior to `(-1)`-truncation (Part I, Chs. 1–2 Pareto antichains in `U(Ext(T_0))`), isolating *variant aids* via cut-elimination `H^1` ghost scars (Part II, Chs. 3–4), and reifying *the area lying between two routes* via `Isom_(E_0)(U_1, U_2)` & degree-2 Baer sums `U_1 ⊞ U_2` (Part III, Chs. 5–6).",
    "2. **North Star II — 2-Chu–Dialectica & Functional Unwinding** (Chs. 2 & 5: off-diagonal `Conf_2(U)` count bounds vs. diagonal `Delta_U` `Sigma^0_1-LEM` height walls).",
    "3. **North Star III — Strassen–Zuiddam–Fritz Quantitative *Vergleichsstellensätze*** (Ch. 7: `TR_+ -> B` semiring probe hierarchy, planar convex-hull wire prices `W(S) log_2 q`, 3-site Flattening Scotoma, `I = Z + G + L` robust cut rank, and Smith-factor `L_p(M)` Stasis).",
    "4. **North Star IV — Tao's \"Math 2.0\" Concept Compression Under Proof Abundance** (Ch. 8: comparative `.olean` & comonadic-kernel Proof Tomography across `[Alp26]` vs. `ATG`, plus class-level 2-CRM across `(C, S)` & `ElTop_infty`).",
    "5. **North Star V — The Yoneda Epistemic Contract for AI-Native Mathematics** (Cross-cutting `ai/` capsule & `WO-006` Red-Teaming Gates `R1`–`R4`, including AST anti-triviality `GATE_R2_TRIVIAL_WITNESS`).",
]


def load_public_doc_context() -> dict[str, Any]:
    manifest = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    guardrails = tomllib.loads(GUARDRAILS_PATH.read_text(encoding="utf-8")).get("guardrail", [])
    pub_lock = json.loads(PUB_LOCK_PATH.read_text(encoding="utf-8")) if PUB_LOCK_PATH.exists() else {}

    con = duckdb.connect(str(DB_PATH), read_only=True)
    core_rows = con.execute("""
        SELECT n.id, n.kind, n.title, n.chapter, n.section, n.seq_order, n.formal_pkg, n.stratum,
               n.module, n.spec_hash, n.body_hash, n.grounding_hash, n.taint_status,
               cg.cohort, cg.primary_category, cg.blueprint_tier
        FROM nodes n LEFT JOIN claim_groundings cg ON cg.node_id = n.id
        WHERE n.kind NOT IN ('work_item', 'pub_target') ORDER BY n.seq_order, n.id
    """).fetchall()
    work_rows = con.execute("""
        SELECT w.node_id, n.title, n.seq_order, w.milestone, w.milestone_num, w.slice_code,
               w.target_modules_json, w.deliverable_nodes_json, w.guardrails_json,
               w.summary, w.status, w.verified_deliverables, w.total_deliverables
        FROM work_items w JOIN nodes n ON n.id = w.node_id ORDER BY n.seq_order, w.node_id
    """).fetchall()
    pub_rows = con.execute("""
        SELECT p.node_id, n.title, p.channel, p.sensitivity, p.outputs_json, p.published_paths_json
        FROM pub_targets p JOIN nodes n ON n.id = p.node_id ORDER BY n.seq_order, p.node_id
    """).fetchall()
    edge_counts = dict(con.execute("SELECT fiber, COUNT(*) FROM edges GROUP BY fiber ORDER BY fiber").fetchall())
    total_edges = con.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
    decl_count = con.execute("SELECT COUNT(*) FROM decl_ownership").fetchone()[0]
    headline_rows = con.execute("""
        SELECT e.src_id, n.title, n.stratum, n.spec_hash, cg.blueprint_tier
        FROM edges e JOIN nodes n ON n.id = e.src_id LEFT JOIN claim_groundings cg ON cg.node_id = n.id
        WHERE e.dst_id = 'pub:doc:repo-frontdoor' AND e.fiber = 'prose_paraphrase'
        ORDER BY n.seq_order, e.src_id
    """).fetchall()
    con.close()

    return {
        "manifest": manifest, "guardrails": guardrails, "pub_lock": pub_lock,
        "core_nodes": [{"id": r[0], "kind": r[1], "title": r[2], "chapter": r[3], "section": r[4], "seq_order": r[5], "formal_pkg": r[6], "stratum": r[7], "module": r[8], "spec_hash": r[9], "body_hash": r[10], "grounding_hash": r[11], "taint_status": r[12], "cohort": r[13] or ("Cohort II" if r[1] == "symbol" else "Other"), "primary_category": r[14] or "", "blueprint_tier": r[15] or "none"} for r in core_rows],
        "work_items": [{"id": r[0], "title": r[1], "seq_order": r[2], "milestone": r[3], "milestone_num": r[4], "slice_code": r[5], "target_modules": json.loads(r[6]), "deliverable_nodes": json.loads(r[7]), "guardrails": json.loads(r[8]), "summary": r[9], "status": r[10], "verified_deliverables": r[11], "total_deliverables": r[12]} for r in work_rows],
        "pub_targets": [{"id": r[0], "title": r[1], "channel": r[2], "sensitivity": r[3], "outputs": json.loads(r[4]), "published_paths": json.loads(r[5])} for r in pub_rows],
        "edge_counts": edge_counts, "total_edges": total_edges, "decl_count": decl_count,
        "headlines": [{"id": r[0], "title": r[1], "stratum": r[2], "spec_hash": r[3], "blueprint_tier": r[4] or "none"} for r in headline_rows],
    }


def _pdf_labels(rel_path: str) -> tuple[str, str, str]:
    fname = Path(rel_path).name
    known = {
        "crm_vol3_monograph.pdf": ("Monograph PDF", "Royal Octavo Monograph PDF"),
        "crm_vol3_claims_ledger.pdf": ("Master Claims Ledger PDF", "Four-Part Master Claims & Grounding Ledger PDF"),
        "course_pack_ch01_witness_quantales_and_atg.pdf": ("Ch. 1 Course Pack PDF", "Standalone Ch. 1 Course Pack PDF"),
        "course_pack_ch02_overlap_cocycles_and_dialectica.pdf": ("Ch. 2 Course Pack PDF", "Standalone Ch. 2 Course Pack PDF"),
        "course_pack_ch03_conservativity_and_choice_scars.pdf": ("Ch. 3 Course Pack PDF", "Standalone Ch. 3 Course Pack PDF"),
        "course_pack_ch04_lax_comma_and_comonadic_scars.pdf": ("Ch. 4 Course Pack PDF", "Standalone Ch. 4 Course Pack PDF"),
        "course_pack_ch05_baer_cohomology_and_unwinding.pdf": ("Ch. 5 Course Pack PDF", "Standalone Ch. 5 Course Pack PDF"),
        "course_pack_ch06_bitorsors_discriminants_tournaments.pdf": ("Ch. 6 Course Pack PDF", "Standalone Ch. 6 Course Pack PDF"),
    }
    if fname in known:
        return known[fname][0], known[fname][1], fname
    lbl = fname.removesuffix(".pdf").replace("_", " ").title()
    return lbl, f"{lbl} PDF", fname


def render_readme(ctx: dict[str, Any]) -> str:
    m = ctx["manifest"]
    gh_repo = m["github_repo"]
    repo_url = str(m["repo_url"]).rstrip("/")
    pages_base = str(m["pages_base_url"]).rstrip("/")
    pages_url = f"{pages_base}/"
    lean_export_url = f"{repo_url}/tree/lean-export"
    llms_url = f"{pages_base}/llms.txt"

    core, wis = ctx["core_nodes"], ctx["work_items"]
    wi_counts = Counter(w["status"] for w in wis)
    stratum_counts = Counter(n["stratum"] for n in core)
    cohort_counts = Counter(n["cohort"] for n in core)
    clean_count = sum(1 for n in core if n["taint_status"] == "CLEAN")
    tainted_count = sum(1 for n in core if n["taint_status"] == "TAINTED")
    formal_nodes = [n for n in core if n["formal_pkg"] == "mathlib_vol3"]
    f_em = sum(1 for n in formal_nodes if n["stratum"] == "emerald")
    f_am = sum(1 for n in formal_nodes if n["stratum"] == "amber")
    f_cr = sum(1 for n in formal_nodes if n["stratum"] == "crimson")
    active_wi = next((w for w in wis if w["status"] == "ACTIVE"), None)

    pdf_rels = [
        "pdfs/crm_vol3_monograph.pdf",
        "pdfs/crm_vol3_claims_ledger.pdf",
        "pdfs/course_pack_ch01_witness_quantales_and_atg.pdf",
        "pdfs/course_pack_ch02_overlap_cocycles_and_dialectica.pdf",
        "pdfs/course_pack_ch03_conservativity_and_choice_scars.pdf",
        "pdfs/course_pack_ch04_lax_comma_and_comonadic_scars.pdf",
        "pdfs/course_pack_ch05_baer_cohomology_and_unwinding.pdf",
        "pdfs/course_pack_ch06_bitorsors_discriminants_tournaments.pdf",
    ]
    inline_pdf_links = " · ".join(f"[{_pdf_labels(rp)[0]}]({pages_base}/{rp})" for rp in pdf_rels)
    table_pdf_rows = [f"| **{_pdf_labels(rp)[1]}** | `gh-pages` PDF | [{_pdf_labels(rp)[2]}]({pages_base}/{rp}) |" for rp in pdf_rels]

    lines = [
        f"# {m['working_title']}",
        f"### *{m['working_subtitle']}*",
        "",
        f"[![Glass-Box Observatory]({pages_base}/badges/observatory.svg)]({pages_url}) "
        f"[![Yoneda AI Capsule]({pages_base}/badges/ai_capsule.svg)]({llms_url})",
        "",
        f"> **[Live Interactive Glass-Box Observatory (GitHub Pages)]({pages_url})** · **[Methodology & R1–R4 Gates (`PROCESS.md`)](PROCESS.md)** · **[10-Slice Project Plan (`ROADMAP.md`)](ROADMAP.md)**  ",
        f"> **Live Royal Octavo PDFs:** {inline_pdf_links}  ",
        f"> **Issue Tracker:** [GitHub Issues]({repo_url}/issues) · [Milestones]({repo_url}/milestones)",
        "",
        f"> **Dual-Pin 5-Fiber 2-CRM Network (`{m['phase']}`, `v{m['version']}`)**  ",
        f"> **Author:** {m['author']} ({m['location']}) · **License:** {m['license']} · **Title Locked:** `{str(m['title_locked']).lower()}`  ",
        f"> **Upstream Vol. I Pin:** `{m['vol1_pinned_head']}` · Concept DOI [`{m['vol1_concept_doi']}`](https://doi.org/{m['vol1_concept_doi']})  ",
        f"> **Upstream Vol. II Pin:** `{m['vol2_pinned_head']}` · Concept DOI [`{m['vol2_concept_doi']}`](https://doi.org/{m['vol2_concept_doi']})",
        "",
        "Volume III develops **Proof-Level 2-CRM**, cut-elimination scars, and quantitative proof tomography on a single-network DuckDB architecture (`build/vol3.duckdb`) with **two OS-locked upstream pins** (`build/vol1_pin/` and `build/vol2_pin/`), **four built-in `WO-006` red-teaming gates (`R1`–`R4`)**, mandatory `_inhabited` premise-inhabitation witnesses on every Cohort I formal node, and a native **Yoneda AI Capsule**.",
        "",
        "## Five Celestial North Stars & Four-Part Architecture",
        "",
        *NORTH_STARS_MD,
        "",
        "## Live Public Surfaces",
        "",
        "| Surface | Channel | Location |",
        "|---|---|---|",
        f"| **Source Repository (`main`)** | GitHub | [{gh_repo}]({repo_url}) |",
        f"| **Glass-Box Interactive Observatory** | `gh-pages` | [{pages_url}]({pages_url}) |",
        f"| **Standalone Lean 4 Workspace** | `lean-export` | [branch `lean-export`]({lean_export_url}) |",
        *table_pdf_rows,
        "| **Methodology & Gates R1–R4** | Repository Doc | [PROCESS.md](PROCESS.md) |",
        "| **10-Slice Volume III Plan** | Repository Doc | [ROADMAP.md](ROADMAP.md) |",
        "",
        "## AI & Formal Math Search Entrypoints (Yoneda Theory Capsule)",
        "",
        "Deterministic **Forgetful Projection `F(X)`** stripping persuasive LaTeX prose and tactic proofs down to exact formal specifications, disjoint Lean 4 declarations (with Gate R2 `_inhabited` witnesses), and Yoneda separation matrices (zero local paths).",
        "",
        "| Artifact | Format | Endpoint |",
        "|---|---|---|",
        f"| **`llms.txt`** (also [`./llms.txt`](llms.txt) on `main`) | `llmstxt.org` Markdown router | [{llms_url}]({llms_url}) |",
        f"| **`ai/CAPSULE_INDEX.json`** | Progressive-disclosure JSON router | [{pages_base}/ai/CAPSULE_INDEX.json]({pages_base}/ai/CAPSULE_INDEX.json) |",
        f"| **`ai/claims.skeleton.jsonl`** | {len(core)} prose-stripped skeletons `F(X)` | [{pages_base}/ai/claims.skeleton.jsonl]({pages_base}/ai/claims.skeleton.jsonl) |",
        f"| **`ai/declarations.lean4.jsonl`** | {ctx['decl_count']} Lean 4 declaration index rows | [{pages_base}/ai/declarations.lean4.jsonl]({pages_base}/ai/declarations.lean4.jsonl) |",
        f"| **`ai/touchstones.yoneda.jsonl`** | Separation matrix & prime transversals | [{pages_base}/ai/touchstones.yoneda.jsonl]({pages_base}/ai/touchstones.yoneda.jsonl) |",
        f"| **`ai/croissant.json`** | MLCommons Croissant 1.0 / Schema.org JSON-LD | [{pages_base}/ai/croissant.json]({pages_base}/ai/croissant.json) |",
        f"| **Branch `lean-export`** | Standalone `mathlib_vol3/` workspace | [branch `lean-export`]({lean_export_url}) |",
        "",
        "## Current Verification Telemetry",
        "",
        f"- **Core Nodes:** `{len(core)}` (`{clean_count}` CLEAN, `{tainted_count}` TAINTED across `{ctx['total_edges']}` directed edges)",
        f"- **10-Slice Blueprint (`nodes/plan/*.toml`):** `{wi_counts.get('VERIFIED', 0)} VERIFIED`, `{wi_counts.get('ACTIVE', 0)} ACTIVE`, `{wi_counts.get('PLANNED', 0)} PLANNED`"
        + (f" — active slice: `{active_wi['id']}` ({active_wi['title']})" if active_wi else ""),
        f"- **Publication Sinks (`nodes/pub/*.toml`):** `{len(ctx['pub_targets'])}` sinks with `0` outgoing core edges",
        f"- **Formal Package (`mathlib_vol3`, `{m['lean_toolchain']}`):** `{ctx['decl_count']}` disjoint Lean 4 declarations across `{len(formal_nodes)}` formal nodes ({f_em} Emerald `[]`, {f_am} constructive Amber Choice-free, {f_cr} Crimson; `<= 450` lines/file, AST anti-triviality Gate R2 `_inhabited` witnesses)",
        f"- **Four-Color Stratum:** Emerald={stratum_counts.get('emerald', 0)}, Amber={stratum_counts.get('amber', 0)}, Crimson={stratum_counts.get('crimson', 0)}, Prose/Symbol/Benchmark={stratum_counts.get('none', 0)}",
        f"- **Cohorts:** I={cohort_counts.get('Cohort I', 0)}, II={cohort_counts.get('Cohort II', 0)}, III={cohort_counts.get('Cohort III', 0)}, IV={cohort_counts.get('Cohort IV', 0)}",
        "",
        "## Headline Verified Nodes (Locked via `prose_paraphrase`)",
        "",
        "| Node ID | Title | Stratum | Blueprint Tier | Spec8 |",
        "|---|---|---|---|---|",
    ]
    for h in ctx["headlines"]:
        lines.append(f"| `{h['id']}` | {h['title']} | {STRATUM_LABELS.get(h['stratum'], h['stratum'])} | `{h['blueprint_tier']}` | `{h['spec_hash'][:8]}` |")
    lines.extend([
        "",
        "## Quickstart & Local Verification",
        "",
        "```bash",
        "python3 scripts/fence_check.py --verify",
        "python3 scripts/compile_db.py",
        "python3 scripts/mine_transversals.py",
        "python3 scripts/emit_public_docs.py --check",
        "python3 scripts/emit_ai_capsule.py --check",
        "python3 scripts/gatekeeper.py --strict-spec",
        "```",
        "",
    ])
    return "\n".join(lines)


def render_process(ctx: dict[str, Any]) -> str:
    m = ctx["manifest"]
    ec = ctx["edge_counts"]
    lines = [
        "# Glass-Box Engineering & Red-Teaming Methodology (`PROCESS.md`)",
        "",
        f"Machine-checked dual-pin 5-fiber architecture powering *{m['working_title']}: {m['working_subtitle']}* (`v{m['version']}`).",
        "",
        "## 1. Dual Immutable Upstream Pins",
        "",
        f"- **Volume I (`build/vol1_pin/`):** Pinned commit `{m['vol1_pinned_head']}`, DOI `{m['vol1_concept_doi']}`.",
        f"- **Volume II (`build/vol2_pin/`):** Pinned commit `{m['vol2_pinned_head']}`, DOI `{m['vol2_concept_doi']}`.",
        "- Verified completely offline by `scripts/fence_check.py --verify` (SHA-256 digests, `(st_mode & 0o222) == 0`, zero escaping symlinks).",
        "",
        "## 2. Five-Fiber Acyclic Network (`build/vol3.duckdb`)",
        "",
        f"Total directed edges: `{ctx['total_edges']}` across `logical_dep` ({ec.get('logical_dep',0)}), `lean_dep` ({ec.get('lean_dep',0)}), `prose_paraphrase` ({ec.get('prose_paraphrase',0)}), `notation` ({ec.get('notation',0)}), and `curriculum` ({ec.get('curriculum',0)}). External `vol1_external` / `vol2_external` boundary nodes have in-degree `0` on `logical_dep`/`lean_dep`.",
        "",
        "## 3. Four Built-In `WO-006` Red-Teaming Gates (`R1`–`R4`)",
        "",
        "1. **`Gate R1` (Forgetful Differential Audit -> `logs/redteam_r1_forgetful_diff.json`):** Compares each node's stripped skeleton `F(node)` (`[spec]`, `witness_scope`, `stratum`) against `[body].tex`, asserting zero undefined `{{sym:...}}` macros, zero unguarded universal over-claims violating `witness_scope`/neutrality, verified `OC-2` `geometric_cue` (`1..25` words, zero rhetorical filler) on every non-`symbol` core node, and 100% locked `prose_paraphrase` `spec_hash` parity.",
        "2. **`Gate R2` (Mandatory `Σ₁` Premise-Inhabitation Witness + AST Anti-Triviality):** Every Cohort I formal node (`mathlib_vol3`, kinds `theorem`/`proposition`/`counterexample`/`lemma`/`corollary`) MUST declare at least one owned declaration ending in `_inhabited`, verified statically in `compile_db.py` and in `.olean` via `AuditEnv.lean` with `0` `sorry`, matching axiom stratum, and AST anti-triviality (`GATE_R2_TRIVIAL_WITNESS`: forbids bare trivial types `True`/`Bool`/`Nat`/`Int`/`Unit`/`PUnit`, forbids `Empty`/`PEmpty` in the type, and requires mentioning at least one primary non-`_inhabited` declaration owned by that node).",
        "3. **`Gate R3` (Anti-Poisson-Bulging Statement Lock -> `logs/redteam_r3_poisson_lock.json`):** Under `gatekeeper.py --strict-spec`, any mutation to a previously locked `spec_hash` without a matching `(node_id, old_spec_hash, new_spec_hash, separating_touchstone, rationale)` entry in `manifest/basis_change_ledger.toml` fails immediately with `POISSON_BULGE_DETECTED`.",
        "4. **`Gate R4` (Seamless Cumulative Obligation Sieve -> `logs/redteam_r4_obligation_sieve.json`):** Enforces `unused_structure_projections == []` (`Tomography.lean`), `unseparated_pairs == 0` (`mine_transversals.py`), `overfull_boxes == 0` across all `8/8` Royal Octavo PDFs, and `emit_ai_capsule.py --check` `PASS`.",
        "",
        "## 4. Ten Precision Guardrails (`manifest/guardrails.toml`)",
        "",
    ]
    for i, g in enumerate(ctx["guardrails"], 1):
        lines.append(f"{i}. **`{g['id']}` — {g['title']}:** {g['statement']}")
    lines.append("")
    return "\n".join(lines)


def render_roadmap(ctx: dict[str, Any]) -> str:
    m, wis = ctx["manifest"], ctx["work_items"]
    counts = Counter(w["status"] for w in wis)
    lines = [
        "# Volume III Project Roadmap — 10-Slice Blueprint (`ROADMAP.md`)",
        "",
        f"Generated deterministically from `build/vol3.duckdb` for **{m['working_title']}** (`{m['phase']}`, `v{m['version']}`).",
        "",
        f"- **Total Slices:** `{len(wis)}` · **VERIFIED:** `{counts.get('VERIFIED',0)}` · **ACTIVE:** `{counts.get('ACTIVE',0)}` · **PLANNED:** `{counts.get('PLANNED',0)}`",
        "",
        "## Five Celestial North Stars & Four-Part Architecture",
        "",
        *NORTH_STARS_MD,
        "",
        "| # | Slice | Milestone | Status | Deliverables | Target Modules | Guardrails |",
        "|---|---|---|---|---|---|---|",
    ]
    for w in wis:
        mods = ", ".join(f"`{x}`" for x in w["target_modules"]) or "—"
        grs = ", ".join(f"`{x}`" for x in w["guardrails"]) or "—"
        lines.append(f"| {w['seq_order']} | `{w['slice_code']}` (`{w['id']}`) | {w['milestone']} | {STATUS_BADGES[w['status']]} | `{w['verified_deliverables']}/{w['total_deliverables']}` | {mods} | {grs} |")
    lines.extend(["", "## Detailed Slice Specifications", ""])
    for w in wis:
        lines.extend([
            f"### {w['seq_order']}. {w['title']} (`{w['id']}`)",
            f"- **Status:** {STATUS_BADGES[w['status']]} (`{w['verified_deliverables']}/{w['total_deliverables']}` deliverables `CLEAN`)",
            f"- **Target Modules:** {', '.join(f'`{x}`' for x in w['target_modules'])}",
            f"- **Deliverables:** {', '.join(f'`{x}`' for x in w['deliverable_nodes'])}",
            f"- **Scope:** {w['summary']}", "",
        ])
    return "\n".join(lines)


def render_citation(ctx: dict[str, Any]) -> str:
    m = ctx["manifest"]
    parts = m["author"].split()
    family, given = parts[-1], " ".join(parts[:-1])
    return "\n".join([
        "cff-version: 1.2.0",
        'message: "If you cite this formalization or monograph draft, please note that title_locked = false and also cite Volumes I and II."',
        f'title: "{m["working_title"]}: {m["working_subtitle"]} (Working Title, title_locked = false)"',
        f'version: "{m["version"]}"',
        "type: software",
        "authors:",
        f'  - family-names: "{family}"',
        f'    given-names: "{given}"',
        f'date-released: "{m["citation_date"]}"',
        'license: "CC-BY-4.0"',
        f'repository-code: "{m["repo_url"]}"',
        f'url: "{m["pages_url"]}"',
        "keywords:",
        '  - "categorical reverse mathematics"',
        '  - "proof-level cohomology"',
        '  - "quantales"',
        '  - "lean4"',
        '  - "proof tomography"',
        "references:",
        "  - type: book",
        '    title: "Categorical Reverse Mathematics — Volume I"',
        f'    doi: "{m["vol1_concept_doi"]}"',
        "  - type: book",
        '    title: "Categorical Reverse Mathematics — Volume II: Universes, Classes, and Higher Fixed Points"',
        f'    doi: "{m["vol2_concept_doi"]}"', "",
    ])


def render_all_docs() -> dict[Path, str]:
    ctx = load_public_doc_context()
    return {
        REPO_ROOT / "README.md": render_readme(ctx),
        REPO_ROOT / "PROCESS.md": render_process(ctx),
        REPO_ROOT / "ROADMAP.md": render_roadmap(ctx),
        REPO_ROOT / "CITATION.cff": render_citation(ctx),
    }


def check_docs_fresh() -> tuple[bool, list[str]]:
    stale = [str(p.relative_to(REPO_ROOT)) for p, exp in render_all_docs().items() if not p.exists() or p.read_text("utf-8") != exp]
    return len(stale) == 0, stale


def main() -> int:
    ap = argparse.ArgumentParser(description="Emit or verify tracked Volume III public docs.")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        ok, stale = check_docs_fresh()
        if not ok:
            sys.stderr.write(f"EMIT_PUBLIC_DOCS_STALE files={stale}\n")
            return 1
        print("EMIT_PUBLIC_DOCS_CHECK_OK files=['README.md', 'PROCESS.md', 'ROADMAP.md', 'CITATION.cff']")
        return 0
    written = []
    for p, txt in render_all_docs().items():
        p.write_text(txt, encoding="utf-8")
        written.append(str(p.relative_to(REPO_ROOT)))
    print(f"EMIT_PUBLIC_DOCS_OK files={written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Emit zero-build-step static Glass-Box Web Observatory (`build/gh_pages/`) for Volume III."""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb

from emit_ai_capsule import emit_or_check as emit_ai_capsule
from export_lean_branch import commit_stage_to_branch

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_DIR = REPO_ROOT / "build"
GH_PAGES_DIR = BUILD_DIR / "gh_pages"
TEX_DIR = BUILD_DIR / "tex"
DB_PATH = BUILD_DIR / "vol3.duckdb"
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
GUARDRAILS_PATH = REPO_ROOT / "manifest" / "guardrails.toml"
PUB_LOCK_PATH = REPO_ROOT / "manifest" / "publication_lock.json"
TOMOGRAPHY_PATH = REPO_ROOT / "logs" / "tomography_report.json"
TRANSVERSAL_PATH = BUILD_DIR / "transversal_tomography.json"
HOME_NEEDLE = "/" + "home/"

PDF_FILES = [
    ("crm_vol3_monograph.pdf", "Royal Octavo Monograph", "Volume III Parts I-III Complete (Chs. 1–6): witness quantales, Russell's socks 3-antichain, Hilbert-24 truncation dichotomy, quantale Heyting residuation, j-transparency vs. Omega_5 schism, overlap 1-cocycles, 2-Chu-Dialectica pairings, Weihrauch-Medvedev split, four-rung conservativity ladder, split vs. unsplit cut scars, S_3 frame torsors, relative Beth & Diaconescu choice split, four-point poset circle, directed lax comma nerves (p ↓ p), N^op infinite tower escape (OC-5), universal comonadic Giraud kernels (OC-4 bridge), degree-2 Baer cohomology, Choice-free polymorphic exponential splitting (OC-3), Borromean BV_4 triads, 2-sock atomic simplicity, Diophantine involution unwinding, non-abelian witness bitorsors (n >= 3), 3-universe contracted Morita composition (OC-3), coherent discriminants, perfect simple BA_5 abelian-blind frame scars, C_2 <-> C_4 tournament selector, BA_4 vs. BS_4/BA_5 slice dichotomy, ATG robust cut-rank pincer, 10 guardrails, and Subject Index."),
    ("crm_vol3_claims_ledger.pdf", "Master Claims & Grounding Ledger", "Cohorts I–IV audit ledger with Gate R2 `_inhabited` witnesses, paraphrase lock matrix, and disjoint Lean 4 declaration census."),
    ("course_pack_ch01_witness_quantales_and_atg.pdf", "Standalone Ch. 1 Course Pack", "Complete Chapter 1 (§§1.1–1.4) curriculum-cone extract terminating at Table 1.2 (Complete Witness-Quantale Atlas)."),
    ("course_pack_ch02_overlap_cocycles_and_dialectica.pdf", "Standalone Ch. 2 Course Pack", "Chapter 2 (§§2.1–2.4) curriculum-cone extract terminating at Table 2.1 (Overlap 1-Cocycles, 2-Chu-Dialectica, & Weihrauch-Medvedev Ledger)."),
    ("course_pack_ch03_conservativity_and_choice_scars.pdf", "Standalone Ch. 3 Course Pack", "Chapter 3 (§§3.1–3.4) curriculum-cone extract terminating at Table 3.1 (Conservativity Ladder, Unsplit Cut Scars, Frame Torsors, & Beth/Diaconescu Split Ledger)."),
    ("course_pack_ch04_lax_comma_and_comonadic_scars.pdf", "Standalone Ch. 4 Course Pack", "Chapter 4 (§§4.1–4.4) curriculum-cone extract terminating at Table 4.1 (Poset Circle, Directed Lax Comma Nerves, Infinite Tower Escape, & Universal Comonadic Kernels Ledger)."),
    ("course_pack_ch05_baer_cohomology_and_unwinding.pdf", "Standalone Ch. 5 Course Pack", "Chapter 5 (§§5.1–5.4) curriculum-cone extract terminating at Table 5.1 (Degree-2 Baer Cohomology, Choice-Free Exp Splitting, Borromean BV_4 Triads, 2-Sock Simplicity, & Diophantine Unwinding Ledger)."),
    ("course_pack_ch06_bitorsors_discriminants_tournaments.pdf", "Standalone Ch. 6 Course Pack", "Chapter 6 & Part III closing (§§6.1–6.4) curriculum-cone extract terminating at Table 6.1 (Non-Abelian Witness Bitorsors, Morita Composition, Coherent Discriminants, Perfect BA_5 Scars, & Slice Tournaments Ledger)."),
]


def scrub_portable(text: str) -> str:
    return re.sub(HOME_NEEDLE + r"[^\s\"'<>]+", "<local-workspace>", text)


def build_network_payload() -> dict[str, Any]:
    manifest = tomllib.loads(MANIFEST_PATH.read_text("utf-8"))
    guardrails = tomllib.loads(GUARDRAILS_PATH.read_text("utf-8")).get("guardrail", [])
    pub_lock = json.loads(PUB_LOCK_PATH.read_text("utf-8")) if PUB_LOCK_PATH.exists() else {}
    tomo = json.loads(TOMOGRAPHY_PATH.read_text("utf-8")) if TOMOGRAPHY_PATH.exists() else {}
    transversal = json.loads(TRANSVERSAL_PATH.read_text("utf-8")) if TRANSVERSAL_PATH.exists() else {}

    con = duckdb.connect(str(DB_PATH), read_only=True)
    node_rows = con.execute("""
        SELECT n.id, n.kind, n.title, n.chapter, n.section, n.seq_order, n.axis, n.grounding_tier,
               n.formal_pkg, n.stratum, n.module, n.decl_names_json, n.expected_axioms_json,
               n.spec_hash, n.body_hash, n.grounding_hash, n.taint_status, n.taint_reason,
               n.file_path, n.raw_json, cg.cohort, cg.primary_category, cg.blueprint_tier,
               cg.characterization_types_json, cg.witness_scope, cg.dual_pillars_json,
               vr.actual_axioms_json
        FROM nodes n LEFT JOIN claim_groundings cg ON cg.node_id=n.id
        LEFT JOIN verification_receipts vr ON vr.node_id=n.id ORDER BY n.seq_order, n.id
    """).fetchall()
    edge_rows = con.execute("SELECT src_id, dst_id, fiber, metadata_json FROM edges ORDER BY fiber, src_id, dst_id").fetchall()
    work_rows = con.execute("""
        SELECT w.node_id, n.title, n.seq_order, w.milestone, w.milestone_num, w.slice_code,
               w.target_modules_json, w.deliverable_nodes_json, w.guardrails_json,
               w.summary, w.status, w.verified_deliverables, w.total_deliverables
        FROM work_items w JOIN nodes n ON n.id=w.node_id ORDER BY n.seq_order, w.node_id
    """).fetchall()
    pub_rows = con.execute("""
        SELECT p.node_id, n.title, p.channel, p.sensitivity, p.outputs_json,
               p.cone_hash, p.locked_cone_hash, p.pub_status, p.pub_reason, p.published_paths_json
        FROM pub_targets p JOIN nodes n ON n.id=p.node_id ORDER BY n.seq_order, p.node_id
    """).fetchall()
    decl_rows = con.execute("SELECT decl_or_cert, node_id, ownership_kind FROM decl_ownership ORDER BY node_id, decl_or_cert").fetchall()
    sym_rows = con.execute("SELECT macro_key, symbol_node_id, latex_macro, description FROM symbols ORDER BY macro_key").fetchall()
    con.close()

    nodes = []
    for r in node_rows:
        raw_obj = json.loads(scrub_portable(r[19]))
        spec = raw_obj.get("spec", {}) if isinstance(raw_obj.get("spec"), dict) else {}
        body = raw_obj.get("body", {}) if isinstance(raw_obj.get("body"), dict) else {}
        cohort = r[20] or ("Cohort II" if r[1] == "symbol" else ("Project Plan" if r[1] == "work_item" else ("Publication Sink" if r[1] == "pub_target" else "Other")))
        nodes.append({
            "id": r[0], "kind": r[1], "is_core": r[1] not in ("work_item", "pub_target"), "cohort": cohort,
            "title": r[2], "chapter": r[3], "section": r[4], "seq_order": r[5], "axis": r[6],
            "grounding_tier": r[7], "formal_pkg": r[8], "stratum": r[9], "module": r[10] or "",
            "decl_names": json.loads(r[11]), "actual_axioms": json.loads(r[26]) if r[26] else json.loads(r[12]),
            "inhabitation_decls": spec.get("inhabitation_decls", []),
            "spec_hash": r[13], "body_hash": r[14], "grounding_hash": r[15],
            "taint_status": r[16], "taint_reason": r[17], "file_path": r[18],
            "primary_category": r[21] or "", "blueprint_tier": r[22] or "none",
            "witness_scope": r[24] or "", "statement": spec.get("statement", spec.get("contract", "")),
            "lean_signature": spec.get("mathlib", {}).get("lean_signature", "") if isinstance(spec.get("mathlib"), dict) else "",
        })
    core = [n for n in nodes if n["is_core"]]
    metrics = {
        "total_nodes": len(nodes), "core_nodes": len(core),
        "core_clean": sum(1 for n in core if n["taint_status"] == "CLEAN"),
        "core_tainted": sum(1 for n in core if n["taint_status"] == "TAINTED"),
        "work_items_total": len(work_rows),
        "work_items_counts": dict(Counter(r[10] for r in work_rows)),
        "pub_targets_total": len(pub_rows),
        "pub_targets_clean": sum(1 for r in pub_rows if r[7] == "CLEAN"),
        "total_edges": len(edge_rows),
        "edges_by_fiber": dict(Counter(r[2] for r in edge_rows)),
        "strata": dict(Counter(n["stratum"] for n in core)),
        "decl_ownership_count": len(decl_rows),
    }
    pdfs = [{
        "filename": fn, "href": f"pdfs/{fn}", "label": lbl, "description": desc,
        "available": (TEX_DIR / fn).exists(),
        "size_kb": round((TEX_DIR / fn).stat().st_size / 1024, 1) if (TEX_DIR / fn).exists() else 0,
    } for fn, lbl, desc in PDF_FILES]
    return {
        "schema": "vol3.observatory.v1",
        "meta": {k: manifest.get(k, "") for k in ("working_title", "working_subtitle", "version", "phase", "active_slice", "citation_date", "author", "license", "lean_toolchain", "github_repo", "repo_url", "pages_url", "vol1_pinned_head", "vol1_concept_doi", "vol2_pinned_head", "vol2_concept_doi")} | {"lean_export_commit": pub_lock.get("lean_export_commit", "")},
        "metrics": metrics, "nodes": nodes,
        "edges": [{"src": r[0], "dst": r[1], "fiber": r[2], "metadata": json.loads(r[3])} for r in edge_rows],
        "work_items": [{"id": r[0], "title": r[1], "seq_order": r[2], "milestone": r[3], "milestone_num": r[4], "slice_code": r[5], "target_modules": json.loads(r[6]), "deliverable_nodes": json.loads(r[7]), "guardrails": json.loads(r[8]), "summary": r[9], "status": r[10], "verified_deliverables": r[11], "total_deliverables": r[12]} for r in work_rows],
        "pub_targets": [{"id": r[0], "title": r[1], "channel": r[2], "sensitivity": r[3], "cone_hash": r[5], "pub_status": r[7], "published_paths": json.loads(r[9])} for r in pub_rows],
        "decl_ownership": [{"decl": r[0], "node_id": r[1], "kind": r[2]} for r in decl_rows],
        "symbols": [{"macro_key": r[0], "node_id": r[1], "latex": r[2], "description": r[3]} for r in sym_rows],
        "guardrails": guardrails, "pdfs": pdfs, "kernel_tomography": tomo, "transversal_tomography": transversal,
    }


def render_badge_svg(payload: dict[str, Any]) -> str:
    m = payload["metrics"]
    ver = str(payload["meta"].get("version", ""))
    right = f"{m['core_clean']}/{m['core_nodes']} CLEAN · v{ver}" if m["core_tainted"] == 0 else f"{m['core_tainted']} TAINTED"
    bg = "#0f766e" if m["core_tainted"] == 0 else "#b45309"
    lw, rw = 176, max(136, len(right) * 7 + 28)
    tw, aria = lw + rw, html.escape(f"GLASS-BOX OBSERVATORY: {right}")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="28" role="img" aria-label="{aria}"><title>{aria}</title>'
        f'<clipPath id="c"><rect width="{tw}" height="28" rx="4" fill="#fff"/></clipPath>'
        f'<g clip-path="url(#c)"><rect width="{lw}" height="28" fill="#0f172a"/><rect x="{lw}" width="{rw}" height="28" fill="{bg}"/></g>'
        f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="10.5" font-weight="700">'
        f'<text x="{lw/2:.1f}" y="17.5">GLASS-BOX OBSERVATORY</text><text x="{lw+rw/2:.1f}" y="17.5">{html.escape(right)}</text></g></svg>\n'
    )


def render_styles_css() -> str:
    return """/* Swiss-Modernist Academic Observatory — CRM Volume III */
:root{--bg:#f8fafc;--surface:#fff;--ink:#0f172a;--muted:#475569;--border:#cbd5e1;--accent:#1b365d;--emerald:#166534;--emerald-bg:#dcfce7;--amber:#b45309;--amber-bg:#fef3c7;--sapphire:#1d4ed8;--sapphire-bg:#dbeafe}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,system-ui,-apple-system,sans-serif;line-height:1.5}
a{color:var(--sapphire)}code,pre{font-family:ui-monospace,Menlo,monospace;font-size:.86em}
.hdr{background:var(--surface);border-bottom:2px solid var(--accent);padding:1.4rem clamp(1rem,3vw,2.5rem)}
.hdr h1{margin:.15rem 0;font-family:Georgia,serif;font-size:clamp(1.4rem,2.4vw,2rem)}.sub{font-family:Georgia,serif;font-style:italic;color:var(--muted);margin:.2rem 0 .7rem}
.wrap{max-width:1320px;margin:0 auto;padding:1rem clamp(1rem,3vw,2.5rem) 2.5rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:.75rem;margin-bottom:1.25rem}
.card{background:var(--surface);border:1px solid var(--border);border-left:4px solid var(--accent);padding:.7rem .9rem}
.lbl{font-size:.7rem;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);font-weight:700}.val{font-size:1.3rem;font-weight:700}
section{background:var(--surface);border:1px solid var(--border);padding:1rem 1.2rem;margin-bottom:1.1rem}
section h2{margin:0 0 .7rem;font-size:1.05rem;color:var(--accent);border-bottom:1px solid var(--border);padding-bottom:.35rem}
table{width:100%;border-collapse:collapse;font-size:.85rem}th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid #e2e8f0;vertical-align:top}
.badge{display:inline-block;padding:.1rem .45rem;border-radius:3px;font-size:.74rem;font-weight:700;background:#e2e8f0}
.b-emerald,.b-CLEAN,.b-VERIFIED{background:var(--emerald-bg);color:var(--emerald)}.b-ACTIVE{background:var(--sapphire-bg);color:var(--sapphire)}.b-amber{background:var(--amber-bg);color:var(--amber)}
.pills{display:flex;flex-wrap:wrap;gap:.45rem;margin-top:.5rem}.pills a{background:#f1f5f9;border:1px solid var(--border);padding:.25rem .55rem;font-size:.8rem;text-decoration:none}
"""


def render_app_js() -> str:
    return """(async () => {
  const res = await fetch('data/network.json');
  const d = await res.json();
  const el = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  el('pdf-tbody').innerHTML = d.pdfs.map(p => `<tr><td><a href="${esc(p.href)}"><strong>${esc(p.label)}</strong></a></td><td>${esc(p.filename)}</td><td>${p.size_kb} KB</td><td>${esc(p.description)}</td></tr>`).join('');
  el('nodes-tbody').innerHTML = d.nodes.filter(n => n.is_core).map(n => `<tr><td><code>${esc(n.id)}</code></td><td>${esc(n.title)}</td><td>${esc(n.cohort)}</td><td><span class="badge b-${esc(n.stratum)}">${esc(n.stratum)}</span></td><td><span class="badge b-${esc(n.taint_status)}">${esc(n.taint_status)}</span></td><td><code>${esc((n.inhabitation_decls||[]).join(', ')||'—')}</code></td><td><code>${esc(n.spec_hash.slice(0,8))}</code></td></tr>`).join('');
  el('plan-tbody').innerHTML = d.work_items.map(w => `<tr><td>${w.seq_order}</td><td><code>${esc(w.slice_code)}</code></td><td>${esc(w.title)}</td><td><span class="badge b-${esc(w.status)}">${esc(w.status)}</span></td><td>${w.verified_deliverables}/${w.total_deliverables}</td><td>${esc(w.summary)}</td></tr>`).join('');
  el('guard-tbody').innerHTML = d.guardrails.map(g => `<tr><td><code>${esc(g.id)}</code></td><td><strong>${esc(g.title)}</strong></td><td>${esc(g.statement)}</td></tr>`).join('');
  const grids = (d.transversal_tomography && d.transversal_tomography.grids) || [];
  el('grid-wrap').innerHTML = grids.map(g => {
    const po = g.probes.map(p => p.id);
    const hdr = `<tr><th>Doctrine</th>${po.map(p => `<th>${esc(p)}</th>`).join('')}</tr>`;
    const rows = g.touchstones.map(t => { const sat = new Set(t.sat || []); return `<tr><td><strong>${esc(t.label)}</strong></td>${po.map(p => `<td>${sat.has(p)?'1':'0'}</td>`).join('')}</tr>`; }).join('');
    return `<p><strong>${esc(g.title)}</strong> — <code>unseparated_pairs=${g.unseparated_pairs}</code></p><table><thead>${hdr}</thead><tbody>${rows}</tbody></table>`;
  }).join('');
})();
"""


def render_index_html(payload: dict[str, Any]) -> str:
    m, mt = payload["meta"], payload["metrics"]
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{html.escape(m['working_title'])} — Glass-Box Observatory</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <header class="hdr">
    <div style="font-size:.75rem;font-weight:700;letter-spacing:.08em;color:#1b365d">GLASS-BOX 5-FIBER 2-CRM OBSERVATORY · {html.escape(m['phase'])} · v{html.escape(m['version'])}</div>
    <h1>{html.escape(m['working_title'])}</h1>
    <div class="sub">{html.escape(m['working_subtitle'])}</div>
    <div class="pills">
      <a href="{html.escape(m['repo_url'])}">GitHub Source (main)</a>
      <a href="{html.escape(m['repo_url'])}/tree/lean-export">lean-export Branch</a>
      <a href="llms.txt">llms.txt (AI Capsule)</a>
      <a href="ai/CAPSULE_INDEX.json">CAPSULE_INDEX.json</a>
      <a href="ai/croissant.json">Croissant JSON-LD</a>
      <a href="data/network.json">network.json</a>
    </div>
  </header>
  <main class="wrap">
    <div class="grid">
      <div class="card"><div class="lbl">Core Nodes</div><div class="val">{mt['core_clean']}/{mt['core_nodes']} CLEAN</div></div>
      <div class="card"><div class="lbl">5-Fiber Edges</div><div class="val">{mt['total_edges']}</div></div>
      <div class="card"><div class="lbl">Lean 4 Declarations</div><div class="val">{mt['decl_ownership_count']}</div></div>
      <div class="card"><div class="lbl">Publication Sinks</div><div class="val">{mt['pub_targets_clean']}/{mt['pub_targets_total']} CLEAN</div></div>
      <div class="card"><div class="lbl">Upstream Pins</div><div class="val" style="font-size:.95rem">I:{html.escape(m['vol1_pinned_head'])} · II:{html.escape(m['vol2_pinned_head'])}</div></div>
    </div>
    <section><h2>Royal Octavo PDF Artifacts</h2><table><thead><tr><th>Document</th><th>File</th><th>Size</th><th>Description</th></tr></thead><tbody id="pdf-tbody"></tbody></table></section>
    <section><h2>Core Claims, Strata &amp; Gate R2 Witnesses</h2><table><thead><tr><th>Node ID</th><th>Title</th><th>Cohort</th><th>Stratum</th><th>Status</th><th>Gate R2 (<code>_inhabited</code>)</th><th>Spec8</th></tr></thead><tbody id="nodes-tbody"></tbody></table></section>
    <section><h2>10-Slice Volume III Project Plan</h2><table><thead><tr><th>#</th><th>Slice</th><th>Title</th><th>Status</th><th>Progress</th><th>Summary</th></tr></thead><tbody id="plan-tbody"></tbody></table></section>
    <section><h2>Hypergraph Separation Matrices</h2><div id="grid-wrap"></div></section>
    <section><h2>Ten Cross-Volume Precision Guardrails</h2><table><thead><tr><th>ID</th><th>Title</th><th>Statement</th></tr></thead><tbody id="guard-tbody"></tbody></table></section>
  </main>
  <script src="app.js"></script>
</body>
</html>
"""


def emit_observatory() -> dict[str, Any]:
    payload = build_network_payload()
    GH_PAGES_DIR.mkdir(parents=True, exist_ok=True)
    for sub in ("data", "badges", "pdfs"):
        (GH_PAGES_DIR / sub).mkdir(parents=True, exist_ok=True)
    (GH_PAGES_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (GH_PAGES_DIR / "styles.css").write_text(render_styles_css(), encoding="utf-8")
    (GH_PAGES_DIR / "app.js").write_text(render_app_js(), encoding="utf-8")
    (GH_PAGES_DIR / "index.html").write_text(render_index_html(payload), encoding="utf-8")
    net_json = json.dumps(payload, indent=2) + "\n"
    assert HOME_NEEDLE not in net_json, "Forbidden local path in network.json"
    (GH_PAGES_DIR / "data" / "network.json").write_text(net_json, encoding="utf-8")
    (GH_PAGES_DIR / "badges" / "observatory.svg").write_text(render_badge_svg(payload), encoding="utf-8")
    if emit_ai_capsule(check=False) != 0:
        raise RuntimeError("emit_ai_capsule failed")
    copied = []
    for fname, _, _ in PDF_FILES:
        src = TEX_DIR / fname
        if src.exists():
            shutil.copy2(src, GH_PAGES_DIR / "pdfs" / fname)
            copied.append(fname)
    return {"payload": payload, "copied_pdfs": copied}


def main() -> int:
    ap = argparse.ArgumentParser(description="Emit static Glass-Box Observatory into build/gh_pages/.")
    ap.add_argument("--commit-branch", default="")
    args = ap.parse_args()
    res = emit_observatory()
    mt = res["payload"]["metrics"]
    commit_sha = ""
    if args.commit_branch:
        commit_sha = commit_stage_to_branch(
            GH_PAGES_DIR, args.commit_branch,
            f"chore(gh-pages): publish Vol III Glass-Box Observatory ({mt['core_clean']}/{mt['core_nodes']} CLEAN)",
        )
    print(f"EMIT_OBSERVATORY_OK nodes={mt['total_nodes']} edges={mt['total_edges']} pdfs={res['copied_pdfs']} branch={args.commit_branch or 'none'} commit={commit_sha or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

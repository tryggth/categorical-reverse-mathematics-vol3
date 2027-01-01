#!/usr/bin/env python3
"""Deterministic Yoneda AI Capsule exporter for Volume III (<= 450 lines)."""
from __future__ import annotations
import argparse, gzip, hashlib, html, io, json, re, sys, tarfile, tomllib
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
import duckdb

ROOT = Path(__file__).resolve().parent.parent
GH, AI = ROOT / "build/gh_pages", ROOT / "build/gh_pages/ai"
TAR_PATH, HOME_NEEDLE = ROOT / "build/crm_vol3_yoneda_ai_capsule.tar.gz", "/" + "home/"
FIBERS = ("logical_dep", "lean_dep", "prose_paraphrase", "notation", "curriculum")
BANNED_CUE_RE = re.compile(r"\b(?:clearly|obviously|seamlessly|interestingly|in\s+this\s+section|as\s+shown\s+above)\b", re.I)
CHAPTER_THEMES = {
    "ch01": "Chapter 1 Complete (§§1.1–1.4): Witness Quantales, Hilbert-24 Truncation Dichotomy, Quantale Residuation, j-Transparency, & ATG Probes",
    "ch02": "Chapter 2 Complete (§§2.1–2.4): Overlap 1-Cocycles on Pi_2-Subtoposes, 2-Chu-Dialectica Pairings, & Weihrauch-Medvedev Bifurcation",
    "ch03": "Chapter 3 Complete (§§3.1–3.4): Surjective vs. Connected Conservativity, Unsplit Cut-Elimination Scars, S_3 Frame Torsors, & Beth/Diaconescu Choice Split",
    "ch04": "Chapter 4 Complete (§§4.1–4.4): Four-Point Poset Circle, Directed Lax Comma Nerves (p ↓ p), Infinite Tower Escape (OC-5), & Universal Comonadic Kernels (OC-4 Bridge)",
    "ch05": "Chapter 5 Complete (§§5.1–5.4): Degree-2 Baer Cohomology, Choice-Free Polymorphic Exp Splitting (OC-3), Borromean BV_4 Triads, 2-Sock Simplicity, & Diophantine Unwinding (OC-5)",
    "ch06": "Part III & Chapter 6 Complete (§§6.1–6.4): Non-Abelian Witness Bitorsors (n >= 3), Choice-Free 3-Universe Morita Composition (OC-3), Coherent Discriminants, Perfect Simple BA_5 Scars, & C_2 <-> C_4 Slice Tournaments",
}
j_compact = lambda o: json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
j_pretty = lambda o: json.dumps(o, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
read_json = lambda p: json.loads(p.read_text("utf-8")) if p.exists() else {}

def load_inputs() -> dict[str, Any]:
    m = tomllib.loads((ROOT / "manifest.toml").read_text("utf-8"))
    g = tomllib.loads((ROOT / "manifest/guardrails.toml").read_text("utf-8")).get("guardrail", [])
    audit, tomo = read_json(ROOT / "logs/audit_env.json"), read_json(ROOT / "logs/tomography_report.json")
    con = duckdb.connect(str(ROOT / "build/vol3.duckdb"), read_only=True)
    nodes = con.execute("""SELECT n.id,n.kind,n.title,n.chapter,n.section,n.axis,n.formal_pkg,n.stratum,n.module,
      n.expected_axioms_json,n.spec_hash,n.raw_json,cg.cohort,cg.blueprint_tier,cg.witness_scope,vr.actual_axioms_json
      FROM nodes n LEFT JOIN claim_groundings cg ON cg.node_id=n.id LEFT JOIN verification_receipts vr ON vr.node_id=n.id
      WHERE n.kind NOT IN ('work_item','pub_target') ORDER BY n.seq_order,n.id""").fetchall()
    edges = con.execute("SELECT src_id,dst_id,fiber FROM edges ORDER BY fiber,src_id,dst_id").fetchall()
    decls = con.execute("SELECT decl_or_cert,node_id,ownership_kind FROM decl_ownership ORDER BY node_id,ownership_kind,decl_or_cert").fetchall()
    syms = con.execute("SELECT macro_key,symbol_node_id,latex_macro,description FROM symbols ORDER BY macro_key").fetchall()
    if (ROOT / "build/transversal_tomography.json").exists():
        grids = read_json(ROOT / "build/transversal_tomography.json").get("grids", [])
    else:
        from mine_transversals import mine_single_grid
        grids = [mine_single_grid({**json.loads(r[5]), "grid_id": r[0], "title": r[1], "chapter": r[2], "file_path": r[3], "grid_hash": r[4]})
                 for r in con.execute("SELECT grid_id,title,chapter,file_path,grid_hash,raw_json FROM incidence_grids ORDER BY grid_id").fetchall()]
    con.close()
    return dict(m=m, g=g, audit={n["id"]: n.get("actual_axioms", []) for n in audit.get("nodes", [])},
                tomo={n["id"]: n for n in tomo.get("nodes", [])}, nodes=nodes, edges=edges, decls=decls, syms=syms, grids=grids)

def build_badge_svg(left: str, right: str) -> str:
    lw, rw = 148, max(214, len(right) * 7 + 26)
    tw, aria = lw + rw, html.escape(f"{left}: {right}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="28" role="img" aria-label="{aria}"><title>{aria}</title>'
            f'<linearGradient id="ai-sheen" x2="0" y2="100%"><stop offset="0" stop-color="#fff" stop-opacity=".12"/><stop offset="1" stop-opacity=".12"/></linearGradient>'
            f'<clipPath id="ai-clip"><rect width="{tw}" height="28" rx="4" fill="#fff"/></clipPath>'
            f'<g clip-path="url(#ai-clip)"><rect width="{lw}" height="28" fill="#0f172a"/><rect x="{lw}" width="{rw}" height="28" fill="#1d4ed8"/><rect width="{tw}" height="28" fill="url(#ai-sheen)"/></g>'
            f'<g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" text-rendering="geometricPrecision" font-size="10.5" font-weight="700">'
            f'<text x="{lw/2:.1f}" y="18.5" fill="#010101" fill-opacity=".35">{html.escape(left)}</text><text x="{lw/2:.1f}" y="17.5" fill="#f8fafc">{html.escape(left)}</text>'
            f'<text x="{lw+rw/2:.1f}" y="18.5" fill="#010101" fill-opacity=".35">{html.escape(right)}</text><text x="{lw+rw/2:.1f}" y="17.5" fill="#fff">{html.escape(right)}</text></g></svg>\n')

def build_artifacts() -> dict[Path, bytes]:
    d = load_inputs()
    m, base = d["m"], str(d["m"]["pages_base_url"]).rstrip("/")
    repo_url = str(m.get("repo_url") or f"https://github.com/{m['github_repo']}").rstrip("/")
    v1_doi, v2_doi = str(m["vol1_concept_doi"]).strip(), str(m["vol2_concept_doi"]).strip()
    core_ids = {r[0] for r in d["nodes"]}
    adj_in = {i: {f: [] for f in FIBERS} for i in core_ids}
    adj_out = {i: {f: [] for f in FIBERS} for i in core_ids}
    for s, t, f in d["edges"]:
        if s in core_ids and t in core_ids and f in adj_in[t]:
            adj_out[s][f].append(t); adj_in[t][f].append(s)
    owned_by: dict[str, list[str]] = defaultdict(list)
    for doc, nid, _ in d["decls"]:
        owned_by[nid].append(doc)
    guardrails = [{"id": x["id"], "title": x["title"], "statement": x["statement"], "anchor": x["anchor"]} for x in d["g"]]
    skeletons, by_id, strata = [], {}, Counter()
    chap_map: dict[str, dict[str, Any]] = defaultdict(lambda: {"axes": set(), "node_ids": [], "strata": Counter()})
    for nid, kind, title, ch, sec, axis, fpkg, stratum, mod, exp_ax, sh, raw_s, cohort, btier, wscope, vr_ax in d["nodes"]:
        raw = json.loads(raw_s); spec = dict(raw.get("spec", {})) if isinstance(raw.get("spec"), dict) else {}
        if kind == "symbol":
            cue = ""
        else:
            raw_cue = raw.get("capsule", {}).get("geometric_cue", "") if isinstance(raw.get("capsule"), dict) else ""
            assert isinstance(raw_cue, str) and raw_cue.strip(), f"Missing [capsule].geometric_cue on {nid}"
            cue = raw_cue.strip()
            assert 1 <= len(cue.split()) <= 25, f"geometric_cue word count out of 1..25 on {nid}: {len(cue.split())}"
            assert not BANNED_CUE_RE.search(cue), f"Banned rhetorical phrase in geometric_cue on {nid}"
        spec["witness_scope"] = wscope or ""
        axioms = d["audit"].get(nid, json.loads(vr_ax) if vr_ax else json.loads(exp_ax))
        tn = d["tomo"].get(nid, {})
        strata[stratum] += 1; chap_map[ch]["axes"].add(axis); chap_map[ch]["node_ids"].append(nid); chap_map[ch]["strata"][stratum] += 1
        rec = dict(id=nid, kind=kind, cohort=cohort or ("Cohort II" if kind == "symbol" else "Other"), chapter=ch, section=sec, title=title,
                   stratum=stratum, formal_pkg=fpkg, blueprint_tier=btier or "none", spec_hash=sh, lean_module=mod or "",
                   geometric_cue=cue,
                   owned_declarations=sorted(owned_by[nid]), inhabitation_decls=sorted(spec.get("inhabitation_decls", [])),
                   formal_spec=spec, actual_axioms=axioms,
                   choice_skolem_signatures=tn.get("choice_skolem_signatures", []),
                   unused_structure_projections=tn.get("unused_structure_projections", []),
                   adjacency={"in": {f: sorted(adj_in[nid][f]) for f in FIBERS}, "out": {f: sorted(adj_out[nid][f]) for f in FIBERS}})
        skeletons.append(rec); by_id[nid] = rec
    decl_rows = [dict(decl_name=doc, ownership_kind=okind, node_id=nid, title=by_id[nid]["title"], formal_pkg=by_id[nid]["formal_pkg"],
                      lean_module=by_id[nid]["lean_module"], stratum=by_id[nid]["stratum"], actual_axioms=by_id[nid]["actual_axioms"],
                      spec_hash=by_id[nid]["spec_hash"], lean_export_branch="lean-export") for doc, nid, okind in d["decls"]]
    touch_rows = []
    for g in sorted(d["grids"], key=lambda x: x["grid_id"]):
        assert int(g["unseparated_pairs"]) == 0, f"unseparated_pairs != 0 in {g['grid_id']}"
        po = [p["id"] for p in g["probes"]]
        touch_rows.append(dict(grid_id=g["grid_id"], title=g["title"], chapter=g["chapter"], grid_hash=g["grid_hash"], probe_order=po,
                               probes=g["probes"], touchstones=g["touchstones"],
                               incidence_matrix={t["id"]: [1 if p in set(t.get("sat", [])) else 0 for p in po] for t in g["touchstones"]},
                               unseparated_pairs=int(g["unseparated_pairs"]), specific_gravity=g["specific_gravity"],
                               implications=[{k: i[k] for k in ("id", "premises", "conclusion", "core_K", "defects_W", "regime", "prime_transversals", "maximal_extents")} for i in g["implications"]]))
    n_skel, n_decl, n_touch = len(skeletons), len(decl_rows), len(touch_rows)
    ep = {k: f"{base}/{p}" for k, p in [("llms_txt", "llms.txt"), ("capsule_index", "ai/CAPSULE_INDEX.json"), ("claims_skeleton", "ai/claims.skeleton.jsonl"),
          ("declarations_lean4", "ai/declarations.lean4.jsonl"), ("touchstones_yoneda", "ai/touchstones.yoneda.jsonl"), ("croissant", "ai/croissant.json"), ("observatory", "")]}
    chapters = {c: {"axes": sorted(v["axes"]), "node_count": len(v["node_ids"]), "node_ids": v["node_ids"], "strata": dict(sorted(v["strata"].items())), "theme": CHAPTER_THEMES.get(c, c)} for c, v in sorted(chap_map.items())}
    idx_obj = {"schema": "vol3.yoneda_ai_capsule_index.v1",
               "capsule_schema_version": "2.0-geometric-cue",
               "project": {"title": m["working_title"], "subtitle": m["working_subtitle"], "version": m["version"], "phase": m["phase"], "citation_date": m["citation_date"],
                           "author": m["author"], "license": "CC-BY-4.0", "lean_toolchain": m["lean_toolchain"], "github_repo": m["github_repo"], "pages_base_url": base,
                           "lean_export_branch": "lean-export", "vol1_concept_doi": v1_doi, "vol1_pinned_head": m["vol1_pinned_head"],
                           "vol2_concept_doi": v2_doi, "vol2_pinned_head": m["vol2_pinned_head"]},
               "counts": {"core_nodes": n_skel, "owned_declarations": n_decl, "touchstone_grids": n_touch, "symbols": len(d["syms"]), "guardrails": len(guardrails)},
               "strata": dict(sorted(strata.items())), "endpoints": ep, "guardrails": guardrails, "chapters": chapters,
               "symbols": [{"key": k, "node_id": nid, "latex": lx, "description": desc} for k, nid, lx, desc in d["syms"]]}
    llms_b = "\n".join([f"# {m['working_title']}: {m['working_subtitle']}", "",
        f"> Machine-verified 5-fiber 2-CRM formal mathematics corpus (`v{m['version']}`, `{m['citation_date']}`): `{n_skel}` core nodes, `{n_decl}` owned Lean 4 declarations (`mathlib_vol3`, AST Gate R2 `_inhabited` witnesses), `{n_touch}` hypergraph grid(s), `0` cycles. Upstream Vol. I DOI: https://doi.org/{v1_doi} (`{m['vol1_pinned_head']}`) · Vol. II DOI: https://doi.org/{v2_doi} (`{m['vol2_pinned_head']}`).", "",
        "## Five Celestial North Stars",
        "- **North Star I — Hilbert's Unpublished 24th Problem (1900):** Refuting uniqueness prior to `(-1)`-truncation (Part I, Chs. 1–2 Pareto antichains in `U(Ext(T_0))`), isolating *variant aids* via cut-elimination `H^1` ghost scars (Part II, Chs. 3–4), and reifying *the area lying between two routes* via `Isom_(E_0)(U_1, U_2)` and degree-2 Baer sums `U_1 ⊞ U_2` (Part III, Chs. 5–6).",
        "- **North Star II — 2-Chu–Dialectica & Functional Unwinding (Chs. 2 & 5):** Off-diagonal `Conf_2(U)` count bounds vs. diagonal `Delta_U` `Sigma^0_1-LEM` height walls.",
        "- **North Star III — Strassen–Zuiddam–Fritz Quantitative *Vergleichsstellensätze* (Ch. 7):** `TR_+ -> B` semiring probe hierarchy, planar convex-hull wire prices `W(S) log_2 q`, 3-site Flattening Scotoma, `I = Z + G + L` robust cut rank, and Smith-factor `L_p(M)` Stasis.",
        "- **North Star IV — Tao's \"Math 2.0\" Concept Compression Under Proof Abundance (Ch. 8):** Comparative `.olean` and comonadic-kernel Proof Tomography across `[Alp26]` vs. `ATG`, plus class-level 2-CRM across `(C, S)` and `ElTop_infty`.",
        "- **North Star V — The Yoneda Epistemic Contract for AI-Native Mathematics:** Cross-cutting `ai/` Capsule and `WO-006` Red-Teaming Gates `R1`–`R4` (including AST anti-triviality `GATE_R2_TRIVIAL_WITNESS`).",
        "",
        "## Precision Guardrails (DO NOT CONFLATE)", *[f"- **`{x['id']}` ({x['title']}):** {x['statement']}" for x in guardrails], "",
        "## Machine-Readable Yoneda AI Capsule Endpoints",
        f"- [CAPSULE_INDEX.json (progressive-disclosure router)]({ep['capsule_index']})",
        f"- [claims.skeleton.jsonl ({n_skel} prose-stripped skeletons F(X))]({ep['claims_skeleton']})",
        f"- [declarations.lean4.jsonl ({n_decl} Lean 4 index rows)]({ep['declarations_lean4']})",
        f"- [touchstones.yoneda.jsonl ({n_touch} separation matrix & prime transversals)]({ep['touchstones_yoneda']})",
        f"- [croissant.json (MLCommons Croissant 1.0 / Schema.org JSON-LD)]({ep['croissant']})",
        f"- [Glass-Box Interactive Observatory]({ep['observatory']})", "",
        "## Standalone Lean 4 Verification",
        f"- Branch [`lean-export`]({repo_url}/tree/lean-export) (`{m['lean_toolchain']}`, standalone `mathlib_vol3/` with `AuditEnv.lean` Gate R2).", "",
        "## Chapter Routing Map",
        *[f"- **`{c}`** ({v['node_count']} nodes; axes: {', '.join(v['axes'])}; strata: {', '.join(f'{k}={n}' for k,n in v['strata'].items())}) — {v['theme']}" for c, v in chapters.items()], ""]).encode("utf-8")
    idx_b, skel_b = j_pretty(idx_obj).encode("utf-8"), ("\n".join(j_compact(x) for x in skeletons) + "\n").encode("utf-8")
    decl_b, touch_b = ("\n".join(j_compact(x) for x in decl_rows) + "\n").encode("utf-8"), ("\n".join(j_compact(x) for x in touch_rows) + "\n").encode("utf-8")
    fspec = [("llms-txt", "llms.txt", "text/markdown", llms_b), ("capsule-index", "ai/CAPSULE_INDEX.json", "application/json", idx_b),
             ("claims-skeleton", "ai/claims.skeleton.jsonl", "application/x-ndjson", skel_b), ("declarations-lean4", "ai/declarations.lean4.jsonl", "application/x-ndjson", decl_b),
             ("touchstones-yoneda", "ai/touchstones.yoneda.jsonl", "application/x-ndjson", touch_b)]
    rs = lambda rid, name, desc, fid, cols: {"@type": "cr:RecordSet", "@id": rid, "name": name, "description": desc,
        "field": [{"@type": "cr:Field", "@id": f"{rid}/{cn}", "name": cn, "dataType": dt, "source": {"fileObject": {"@id": fid}, "extract": {"jsonPath": f"$.{cn}"}}} for cn, dt in cols]}
    croissant = {"@context": {"@language": "en", "@vocab": "https://schema.org/", "sc": "https://schema.org/", "cr": "http://mlcommons.org/croissant/", "dct": "http://purl.org/dc/terms/",
                 "citeAs": "cr:citeAs", "dataType": {"@id": "cr:dataType", "@type": "@vocab"}, "extract": "cr:extract", "field": "cr:field", "fileObject": "cr:fileObject",
                 "jsonPath": "cr:jsonPath", "recordSet": "cr:recordSet", "source": "cr:source", "conformsTo": "dct:conformsTo"},
                 "@type": "sc:Dataset", "conformsTo": "http://mlcommons.org/croissant/1.0", "name": f"{m['working_title']}: {m['working_subtitle']} — Yoneda AI Capsule",
                 "description": "Machine-verified 5-fiber 2-CRM corpus exported as prose-stripped formal skeletons, Lean 4 declaration index, and Yoneda separation matrices.",
                 "version": m["version"], "datePublished": m["citation_date"], "license": "https://creativecommons.org/licenses/by/4.0/", "url": f"{base}/",
                 "creator": {"@type": "sc:Person", "name": m["author"]}, "citeAs": f"{m['author']} ({m['citation_date'][:4]}). {m['working_title']}: {m['working_subtitle']} (v{m['version']}). {repo_url}",
                 "isPartOf": {"@type": "sc:CreativeWorkSeries", "name": "Categorical Reverse Mathematics (Volumes I-III)", "identifier": f"https://doi.org/{v2_doi}", "url": f"https://doi.org/{v2_doi}"},
                 "keywords": ["categorical reverse mathematics", "2-crm", "lean4", "mathlib4", "formal mathematics", "quantales", "proof tomography", "llms-txt", "croissant-ml"],
                 "distribution": [{"@type": "cr:FileObject", "@id": fid, "name": rel, "contentUrl": f"{base}/{rel}", "encodingFormat": mime, "contentSize": str(len(raw)), "sha256": hashlib.sha256(raw).hexdigest()} for fid, rel, mime, raw in fspec],
                 "recordSet": [rs("claims_skeleton", "claims.skeleton.jsonl", "Prose-stripped formal claim skeletons (Forgetful Projection F(X)).", "claims-skeleton", [("id","sc:Text"),("kind","sc:Text"),("cohort","sc:Text"),("chapter","sc:Text"),("stratum","sc:Text"),("spec_hash","sc:Text"),("lean_module","sc:Text"),("geometric_cue","sc:Text")]),
                               rs("declarations_lean4", "declarations.lean4.jsonl", "Disjoint Lean 4 declarations owned in mathlib_vol3.", "declarations-lean4", [("decl_name","sc:Text"),("node_id","sc:Text"),("formal_pkg","sc:Text"),("lean_module","sc:Text"),("stratum","sc:Text"),("spec_hash","sc:Text"),("lean_export_branch","sc:Text")]),
                               rs("touchstones_yoneda", "touchstones.yoneda.jsonl", "Yoneda inhabitation and separation hypergraph matrices.", "touchstones-yoneda", [("grid_id","sc:Text"),("chapter","sc:Text"),("grid_hash","sc:Text"),("unseparated_pairs","sc:Integer")])]}
    crois_b = j_pretty(croissant).encode("utf-8")
    svg_b = build_badge_svg("Yoneda AI Capsule", f"{n_skel} nodes · {n_decl} decls · llms.txt").encode("utf-8")
    tbuf = io.BytesIO()
    with tarfile.open(fileobj=tbuf, mode="w", format=tarfile.USTAR_FORMAT) as tf:
        for rel, raw in sorted([("llms.txt", llms_b), ("ai/CAPSULE_INDEX.json", idx_b), ("ai/claims.skeleton.jsonl", skel_b), ("ai/declarations.lean4.jsonl", decl_b), ("ai/touchstones.yoneda.jsonl", touch_b), ("ai/croissant.json", crois_b)]):
            ti = tarfile.TarInfo(rel); ti.size, ti.mtime, ti.uid, ti.gid, ti.mode = len(raw), 0, 0, 0, 0o644; tf.addfile(ti, io.BytesIO(raw))
    out = {ROOT / "llms.txt": llms_b, GH / "llms.txt": llms_b, AI / "CAPSULE_INDEX.json": idx_b, AI / "claims.skeleton.jsonl": skel_b, AI / "declarations.lean4.jsonl": decl_b,
           AI / "touchstones.yoneda.jsonl": touch_b, AI / "croissant.json": crois_b, GH / "badges/ai_capsule.svg": svg_b, TAR_PATH: gzip.compress(tbuf.getvalue(), mtime=0)}
    for p, raw in out.items():
        assert p == TAR_PATH or HOME_NEEDLE not in raw.decode("utf-8"), f"Forbidden path in {p}"
    return out

def emit_or_check(check: bool = False) -> int:
    arts = build_artifacts()
    if check:
        stale = [str(p.relative_to(ROOT)) for p, raw in sorted(arts.items()) if not p.exists() or p.read_bytes() != raw]
        if stale:
            sys.stderr.write(f"EMIT_AI_CAPSULE_STALE files={stale}\n"); return 1
        idx = json.loads(arts[AI / "CAPSULE_INDEX.json"].decode("utf-8"))["counts"]
        print(f"EMIT_AI_CAPSULE_CHECK_OK skeletons={idx['core_nodes']} declarations={idx['owned_declarations']} touchstones={idx['touchstone_grids']} files={len(arts)}"); return 0
    for p, raw in arts.items():
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(raw)
    idx = json.loads(arts[AI / "CAPSULE_INDEX.json"].decode("utf-8"))["counts"]
    print(f"EMIT_AI_CAPSULE_OK skeletons={idx['core_nodes']} declarations={idx['owned_declarations']} touchstones={idx['touchstone_grids']} files={len(arts)} tar_bytes={len(arts[TAR_PATH])}"); return 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Emit or check the Volume III Yoneda AI Capsule artifacts.")
    ap.add_argument("--check", action="store_true", help="Verify all capsule artifacts match byte-for-byte.")
    raise SystemExit(emit_or_check(check=ap.parse_args().check))

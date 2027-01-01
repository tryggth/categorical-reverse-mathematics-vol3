#!/usr/bin/env python3
"""Slice a standalone Royal Octavo Course Pack from the backward `curriculum` cone (Volume III)."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import duckdb

from emit_tex import BUILD_TEX_DIR, DB_PATH, REPO_ROOT, SOURCEMAPS_DIR, load_context, render_node_tex, tex_escape

COURSE_PACKS: dict[str, dict[str, str]] = {
    "ch01:tab:ch01-complete-witness-quantale-atlas": {
        "stem": "course_pack_ch01_witness_quantales_and_atg",
        "subtitle": r"Standalone Course Pack: Complete Chapter~1 Witness Quantales, Truncation Dichotomy, $j$-Transparency, \& ATG Probes",
        "chapter_title": r"Witness Quantales, Truncation Dichotomy, and $j$-Transparency (Standalone Course Pack)",
        "chapter_label": "ch:course-ch01-quantales-atg",
        "section_title": r"Complete Chapter~1 Curriculum Cone (\S\S 1.1--1.4)",
        "extra_note": r" (complete Chapter~1 \S\S 1.1--1.4 standalone course pack)",
    },
    "ch02:tab:ch02-cocycle-dialectica-weihrauch-ledger": {
        "stem": "course_pack_ch02_overlap_cocycles_and_dialectica",
        "subtitle": r"Standalone Course Pack: Chapter~2 Overlap $1$-Cocycles, $2$-Chu--Dialectica Pairings, \& Weihrauch--Medvedev Bifurcation",
        "chapter_title": r"Overlap $1$-Cocycles, $2$-Chu--Dialectica, and the Weihrauch--Medvedev Split (Standalone Course Pack)",
        "chapter_label": "ch:course-ch02-cocycles-dialectica",
        "section_title": r"Chapter~2 Curriculum Cone (\S\S 2.1--2.4)",
        "extra_note": r" (standalone Chapter~2 \S\S 2.1--2.4 course pack)",
    },
    "ch03:tab:ch03-conservativity-beth-and-choice-scars-ledger": {
        "stem": "course_pack_ch03_conservativity_and_choice_scars",
        "subtitle": r"Standalone Course Pack: Chapter~3 Conservativity Ladder, Unsplit Cut Scars, Frame Torsors, \& Beth--Diaconescu Choice Split",
        "chapter_title": r"Conservativity Ladder, Unsplit Cut Scars, Frame Torsors, and Beth--Diaconescu Split (Standalone Course Pack)",
        "chapter_label": "ch:course-ch03-conservativity-choice-scars",
        "section_title": r"Chapter~3 Curriculum Cone (\S\S 3.1--3.4)",
        "extra_note": r" (standalone Chapter~3 \S\S 3.1--3.4 course pack)",
    },
    "ch04:tab:ch04-lax-comma-and-comonadic-scars-ledger": {
        "stem": "course_pack_ch04_lax_comma_and_comonadic_scars",
        "subtitle": r"Standalone Course Pack: Chapter~4 Poset Circle, Lax Comma Nerves $(p \downarrow p)$, Tower Escape, \& Universal Comonadic Kernels",
        "chapter_title": r"Poset Circle, Directed Lax Comma Nerves, Tower Escape, and Comonadic Kernels (Standalone Course Pack)",
        "chapter_label": "ch:course-ch04-lax-comma-comonadic-scars",
        "section_title": r"Chapter~4 Curriculum Cone (\S\S 4.1--4.4)",
        "extra_note": r" (standalone Chapter~4 \S\S 4.1--4.4 course pack)",
    },
    "ch05:tab:ch05-degree2-baer-borromean-unwinding-ledger": {
        "stem": "course_pack_ch05_baer_cohomology_and_unwinding",
        "subtitle": r"Standalone Course Pack: Chapter~5 Degree-$2$ Baer Cohomology, Choice-Free Exp Splitting, Borromean $\mathbf{B}V_4$, \& Diophantine Unwinding",
        "chapter_title": r"Degree-$2$ Baer Cohomology, Choice-Free Exponential Splitting, Borromean $\mathbf{B}V_4$ Triads, and Diophantine Unwinding (Standalone Course Pack)",
        "chapter_label": "ch:course-ch05-baer-borromean-unwinding",
        "section_title": r"Chapter~5 Curriculum Cone (\S\S 5.1--5.4)",
        "extra_note": r" (standalone Chapter~5 \S\S 5.1--5.4 course pack)",
    },
    "ch06:tab:ch06-bitorsors-discriminants-tournaments-ledger": {
        "stem": "course_pack_ch06_bitorsors_discriminants_tournaments",
        "subtitle": r"Standalone Course Pack: Chapter~6 Non-Abelian Witness Bitorsors, Coherent Discriminants, Perfect $\mathbf{B}A_5$ Scars, \& Slice Tournaments",
        "chapter_title": r"Non-Abelian Witness Bitorsors, Coherent Discriminants, Perfect $\mathbf{B}A_5$ Scars, and Slice Tournaments (Standalone Course Pack)",
        "chapter_label": "ch:course-ch06-bitorsors-discriminants-tournaments",
        "section_title": r"Chapter~6 Curriculum Cone (\S\S 6.1--6.4)",
        "extra_note": r" (standalone Chapter~6 \S\S 6.1--6.4 course pack closing Part~III)",
    },
}


def compute_curriculum_cone(target_id: str) -> list[str]:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    if not con.execute("SELECT COUNT(*) FROM nodes WHERE id = ?", [target_id]).fetchone()[0]:
        raise ValueError(f"Target node '{target_id}' not found in DuckDB.")
    cone_ids = {r[0] for r in con.execute("""
        WITH RECURSIVE cone(id, depth) AS (
          SELECT ?, 0 UNION ALL
          SELECT e.src_id, c.depth + 1 FROM cone c JOIN edges e ON e.dst_id = c.id AND e.fiber = 'curriculum' WHERE c.depth < 100
        ) SELECT DISTINCT id FROM cone
    """, [target_id]).fetchall()}
    seq_map = {r[0]: int(r[1]) for r in con.execute("SELECT id, seq_order FROM nodes").fetchall()}
    edges = con.execute("SELECT DISTINCT src_id, dst_id FROM edges WHERE fiber IN ('curriculum', 'logical_dep', 'lean_dep')").fetchall()
    con.close()

    indeg: dict[str, int] = {nid: 0 for nid in cone_ids}
    adj: dict[str, list[str]] = {nid: [] for nid in cone_ids}
    for src, dst in edges:
        if src in cone_ids and dst in cone_ids and src != dst:
            adj[src].append(dst)
            indeg[dst] += 1
    queue = sorted([nid for nid, d in indeg.items() if d == 0], key=lambda x: (seq_map.get(x, 1000), x))
    ordered: list[str] = []
    while queue:
        curr = queue.pop(0)
        ordered.append(curr)
        for nxt in sorted(adj[curr]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
        queue.sort(key=lambda x: (seq_map.get(x, 1000), x))
    if len(ordered) != len(cone_ids):
        raise RuntimeError("Cycle detected while sorting curriculum cone.")
    return ordered


def emit_course_pack(target_id: str) -> Path:
    if target_id not in COURSE_PACKS:
        raise ValueError(f"Unknown course pack target '{target_id}'. Registered: {sorted(COURSE_PACKS)}")
    cfg = COURSE_PACKS[target_id]
    manifest, _, nodes_meta, symbols, _ = load_context()
    ordered_ids = compute_curriculum_cone(target_id)
    allowed_set = set(ordered_ids)
    excluded_ids = sorted(set(nodes_meta.keys()) - allowed_set)
    cone_payload = sorted([[nid, nodes_meta[nid]["spec_hash"], nodes_meta[nid]["body_hash"]] for nid in ordered_ids], key=lambda r: r[0])
    cone_hash = hashlib.sha256(b"VOL3_COURSE_CONE_V1\x00" + json.dumps(cone_payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()

    target_tex = target_id.replace("_", "\\_")
    lines: list[str] = [
        r"\documentclass[10pt,twoside,openany]{book}",
        r"\input{preamble_vol3}",
        f"\\title{{Course Pack: {tex_escape(nodes_meta[target_id]['title'])}}}",
        f"\\author{{{manifest['author']}}}",
        r"\begin{document}", r"\frontmatter", r"\thispagestyle{empty}", r"\vspace*{0.12\textheight}",
        r"\begin{center}",
        r"  {\LARGE\bfseries Categorical Reverse Mathematics --- Volume~III\par}", r"  \vspace{0.4em}",
        f"  {{\\large\\itshape\\color{{CRMBlue}} {cfg['subtitle']}\\par}}", r"  \vspace{0.8em}",
        f"  {{\\normalsize Sliced from backward \\texttt{{curriculum}} cone of \\texttt{{{target_tex}}}\\par}}",
        r"\end{center}", r"\clearpage", r"\mainmatter", r"\setcounter{secnumdepth}{2}",
        f"\\chapter{{{cfg['chapter_title']}}}\\label{{{cfg['chapter_label']}}}",
        f"\\section{{{cfg['section_title']}}}",
        f"This standalone pack extracts the {len(ordered_ids)}-node backward \\texttt{{curriculum}} cone terminating at \\ref{{{target_id}}}{cfg['extra_note']}.",
        "",
    ]
    intervals: list[dict[str, Any]] = []
    for nid in ordered_ids:
        node = nodes_meta[nid]
        if node["kind"] == "symbol":
            continue
        rendered = render_node_tex(node, symbols, nodes_meta, allowed_ids=allowed_set)
        start_line = len(lines) + 1
        lines.extend([f"% BEGIN_NODE {nid}", *rendered.splitlines(), f"% END_NODE {nid}"])
        intervals.append({"node_id": nid, "start_line": start_line, "end_line": len(lines)})
        lines.append("")
    lines.extend([r"{\raggedright\sloppy", r"\bibliographystyle{plain}", r"\bibliography{references_vol3}", r"}", r"\end{document}", ""])

    BUILD_TEX_DIR.mkdir(parents=True, exist_ok=True)
    SOURCEMAPS_DIR.mkdir(parents=True, exist_ok=True)
    stem = cfg["stem"]
    out_tex = BUILD_TEX_DIR / f"{stem}.tex"
    out_tex.write_text("\n".join(lines), encoding="utf-8")
    (SOURCEMAPS_DIR / f"{stem}.tex.map.json").write_text(json.dumps({"tex_file": str(out_tex.relative_to(REPO_ROOT)), "intervals": intervals}, indent=2) + "\n", encoding="utf-8")

    manifest_path = REPO_ROOT / "build" / "course_pack_manifest.json"
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    packs = manifest_data.get("packs") if isinstance(manifest_data.get("packs"), dict) else {}
    packs = {k: v for k, v in packs.items() if k in COURSE_PACKS}
    packs[target_id] = {
        "target_id": target_id,
        "stem": stem,
        "cone_hash": cone_hash,
        "included_nodes": ordered_ids,
        "excluded_nodes": excluded_ids,
    }
    manifest_data["packs"] = packs
    manifest_data["target_id"] = target_id
    manifest_data["cone_hash"] = cone_hash
    manifest_path.write_text(json.dumps(manifest_data, indent=2) + "\n", encoding="utf-8")
    return out_tex


def main() -> int:
    parser = argparse.ArgumentParser(description="Emit standalone Course Pack PDF source (Volume III).")
    parser.add_argument("--target", default="ch01:tab:ch01-complete-witness-quantale-atlas")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    for tid in (list(COURSE_PACKS) if args.all else [args.target]):
        print(f"SLICE_COURSE_OK target={tid} tex={emit_course_pack(tid).relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Emit Royal Octavo LaTeX monograph, Master Claims & Grounding Ledger, and TeX line sourcemaps (Vol III)."""

from __future__ import annotations

import json
import re
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
GUARDRAILS_PATH = REPO_ROOT / "manifest" / "guardrails.toml"
DB_PATH = REPO_ROOT / "build" / "vol3.duckdb"
BUILD_TEX_DIR = REPO_ROOT / "build" / "tex"
SOURCEMAPS_DIR = REPO_ROOT / "build" / "sourcemaps"

SYM_RE = re.compile(r"\{\{sym:([A-Za-z0-9_.:-]+)\}\}")
REF_RE = re.compile(r"\{\{ref:([A-Za-z0-9_.:-]+)\}\}")
RAW_REF_RE = re.compile(r"\\ref\{([A-Za-z0-9_.:-]+)\}")
USES_PROVES_RE = re.compile(r"\\(uses|proves)\{([^}]*)\}")

STRATUM_STYLES = {
    "emerald": ("CRMEmerald", "Emerald (Axiom-Free)"),
    "amber": ("CRMAmber", "Amber (Propext / Quot)"),
    "crimson": ("CRMCrimson", "Crimson (Classical.choice)"),
}

CHAPTER_HEADERS = {
    "ch01": [
        r"\part*{Overture}",
        r"\chapter{Witness Quantales, Non-Principal Pareto Residua, and Quantitative Proof Probes}\label{ch:witness-quantales-atg}",
        r"\chapterepigraph{A proof is not only a certificate of truth; it is a carrier of cohomological and quantitative structure.}{Volume~III Leitmotiv}",
        "",
    ],
    "ch02": [
        r"\part*{Part I: Witness Quantales, Overlap Cocycles, and Functional Unwinding}",
        r"\chapter{Overlap \texorpdfstring{$1$}{1}-Cocycles on \texorpdfstring{$\Pi_2$}{Pi\_2}-Subtoposes, \texorpdfstring{$2$}{2}-Chu--Dialectica Pairings, and the Weihrauch--Medvedev Bifurcation}\label{ch:overlap-cocycles-dialectica}",
        r"\chapterepigraph{Where local translations meet without a selector bit, the obstruction is a cocycle, the unwinding is a pairing, and the residuum refuses a minimum.}{Part~I Closing Leitmotiv}",
        "",
    ],
    "ch03": [
        r"\part*{Part II: Conservative Surjections and the Ghost Scars of Cut-Elimination}",
        r"\chapter{Surjective vs.\ Connected Geometric Morphisms, Unsplit Cut-Elimination Scars, Frame Torsors, and the Beth--Diaconescu Choice Split}\label{ch:surjection-connected-conservativity}",
        r"\chapterepigraph{A conservative surjection preserves truth across the cover while recording every unsplit witness as a cohomological scar.}{Part~II Opening Leitmotiv}",
        "",
    ],
    "ch04": [
        r"\chapter{Four-Point Poset Circle, Directed Lax Comma Nerves \texorpdfstring{$(p \downarrow p)$}{(p downarrow p)}, Infinite Tower Escape, and Universal Comonadic Kernels}\label{ch:lax-comma-comonadic-scars}",
        r"\chapterepigraph{Where symmetric pullbacks collapse to the diagonal, directed lax comma nerves preserve every specialization edge and comonadic coset orbits classify every $0$-truncated scar.}{Part~II Closing Leitmotiv}",
        "",
    ],
    "ch05": [
        r"\part*{Part III: ``The Area Between Two Routes'': Baer Synthesis, Bitorsors, and Unwinding}",
        r"\chapter{Degree-\texorpdfstring{$2$}{2} Baer Proof Cohomology, Choice-Free Exponential Splitting, Borromean \texorpdfstring{$\mathbf{B}V_4$}{BV\_4} Triads, and Diophantine Involution Unwinding}\label{ch:degree2-baer-borromean-unwinding}",
        r"\chapterepigraph{Between any two degree-$2$ routes lies a bitorsor whose diagonal quotient turns pairwise contradiction into Borromean cancellation and separates count from height.}{Part~III Opening Leitmotiv}",
        "",
    ],
    "ch06": [
        r"\chapter{Non-Abelian Witness Bitorsors, Coherent Discriminants, Perfect \texorpdfstring{$\mathbf{B}A_5$}{BA\_5} Scars, and Slice Tournaments}\label{ch:bitorsors-discriminants-tournaments}",
        r"\chapterepigraph{Once $Z(S_n)$ collapses at degree three, untwisted Baer sums give way to inner-twisted bitorsors, abelian-blind frame scars, and tournament slice obstructions.}{Part~III Closing Leitmotiv}",
        "",
    ],
}

SECTION_TITLES = {
    "1.1": (
        "Upper-Set Residuum Quantales, Russell's Socks Antichains, and ATG Robust Cut-Rank Probes",
        "sec:witness-quantales-atg",
    ),
    "1.2": (
        "Pretopos Witness Bundles and the Hilbert-24 Truncation Uniqueness Dichotomy",
        "sec:hilbert24-truncation-dichotomy",
    ),
    "1.3": (
        r"Upper-Set Quantale Residuation and the \texorpdfstring{$j$}{j}-Transparency Boundary",
        "sec:quantale-residuation-transparency",
    ),
    "1.4": (
        "Open Problem 1.1, Chapter 1 Synthesis, and Complete Witness-Quantale Atlas",
        "sec:ch01-synthesis-atlas",
    ),
    "2.1": (
        r"Two-Cover \texorpdfstring{\v{C}ech}{Cech} Overlap \texorpdfstring{$1$}{1}-Cocycles and Local Gauge Rigidity",
        "sec:ch02-overlap-cocycles",
    ),
    "2.2": (
        r"\texorpdfstring{$2$}{2}-Chu--Dialectica Witness Systems, Currying, and Contraction Cost",
        "sec:ch02-two-chu-dialectica",
    ),
    "2.3": (
        r"The Weihrauch--Medvedev Tagging Bifurcation and Literature Grounding",
        "sec:ch02-weihrauch-medvedev-split",
    ),
    "2.4": (
        r"Open Problem 2.1 and Chapter 2 Closing Ledger",
        "sec:ch02-open-problem-and-ledger",
    ),
    "3.1": (
        r"The Four-Rung Conservativity Ladder and Hyperconnected Separation",
        "sec:ch03-conservativity-ladder",
    ),
    "3.2": (
        r"Split vs.\ Unsplit \texorpdfstring{\'Etale}{Etale} Cut-Elimination Scars and Principal \texorpdfstring{$S_3$}{S\_3} Frame Torsors",
        "sec:ch03-cut-scars-frame-torsors",
    ),
    "3.3": (
        r"Relative Beth Obstruction, External-vs.-Internal Diaconescu Choice Split, and Literature Grounding",
        "sec:ch03-beth-diaconescu-split",
    ),
    "3.4": (
        r"Open Problem 3.1 and Chapter 3 Closing Ledger",
        "sec:ch03-open-problem-and-ledger",
    ),
    "4.1": (
        r"Four-Point Poset Circle, Symmetric Pullback Collapse, and Open $2$-Star Gluing",
        "sec:ch04-poset-circle-symmetric-collapse",
    ),
    "4.2": (
        r"Directed Lax Comma Codescent and Countable \texorpdfstring{$\mathbb{N}^{\mathrm{op}}$}{N\textasciicircum op} Tower Escape",
        "sec:ch04-lax-comma-infinite-escape",
    ),
    "4.3": (
        r"Universal Comonadic Giraud Kernels, \texttt{OC-4} Bridge, and Literature Grounding",
        "sec:ch04-comonadic-kernel-bridge",
    ),
    "4.4": (
        r"Open Problem 4.1 and Chapter 4 / Part II Closing Ledger",
        "sec:ch04-open-problem-and-ledger",
    ),
    "5.1": (
        r"Degree-$2$ Baer Bitorsors and Choice-Free Polymorphic Exponential Splitting",
        "sec:ch05-baer-bitorsors-exp-splitting",
    ),
    "5.2": (
        r"Borromean \texorpdfstring{$\mathbf{B}V_4$}{BV\_4} Witness Synthesis and Russell $2$-Sock Atomic Simplicity",
        "sec:ch05-borromean-bv4-sock-simplicity",
    ),
    "5.3": (
        r"Diagonal Involution Descent, Off-Diagonal Gap Repulsion, and \texorpdfstring{$\Sigma^0_1\text{-}\mathsf{LEM}$}{Sigma0\_1-LEM} Reversal",
        "sec:ch05-diophantine-involution-unwinding",
    ),
    "5.4": (
        r"Open Problem 5.1 and Chapter 5 Summary Ledger",
        "sec:ch05-open-problem-and-ledger",
    ),
    "6.1": (
        r"Inner-Twisted Witness Bitorsors, $S_3$ Collapse, and Morita Composition",
        "sec:ch06-bitorsors-morita-composition",
    ),
    "6.2": (
        r"Coherent Frame Discriminants and Perfect Simple \texorpdfstring{$\mathbf{B}A_5$}{BA\_5} Scars",
        "sec:ch06-discriminants-ba5-scars",
    ),
    "6.3": (
        r"Mostowski--Truss \texorpdfstring{$\mathsf{C}_2 \iff \mathsf{C}_4$}{C2 iff C4} Selector and Slice Tournaments",
        "sec:ch06-tournament-slice-dichotomy",
    ),
    "6.4": (
        r"Open Problem 6.1 and Chapter 6 / Part III Closing Ledger",
        "sec:ch06-open-problem-and-ledger",
    ),
}


def tex_escape(s: str) -> str:
    out = (
        s.replace("\\", "\\textbackslash{}")
        .replace("_", "\\_")
        .replace("^", "\\^{}")
        .replace("&", "\\&")
        .replace("%", "\\%")
        .replace("#", "\\#")
        .replace("$", "\\$")
    )
    unicode_map = {
        "≤": r"$\le$", "≥": r"$\ge$", "≠": r"$\neq$", "→": r"$\to$", "↔": r"$\leftrightarrow$",
        "↦": r"$\mapsto$", "⇒": r"$\Rightarrow$", "⇔": r"$\Leftrightarrow$", "⊣": r"$\dashv$",
        "↪": r"$\hookrightarrow$", "↠": r"$\twoheadrightarrow$", "×": r"$\times$", "∈": r"$\in$",
        "∉": r"$\notin$", "⊆": r"$\subseteq$", "⊈": r"$\not\subseteq$", "⊊": r"$\subsetneq$",
        "⊂": r"$\subset$", "∪": r"$\cup$", "∩": r"$\cap$", "⊔": r"$\sqcup$", "⊓": r"$\sqcap$",
        "∖": r"$\setminus$", "∧": r"$\wedge$", "∨": r"$\vee$", "¬": r"$\neg$", "∀": r"$\forall$",
        "∃": r"$\exists$", "∅": r"$\emptyset$", "⊥": r"$\bot$", "⊤": r"$\top$", "≅": r"$\cong$",
        "≃": r"$\simeq$", "⊢": r"$\vdash$", "⊨": r"$\models$", "⊬": r"$\not\vdash$", "↓": r"$\downarrow$",
        "↑": r"$\uparrow$", "∣": r"$\mid$", "∞": r"$\infty$", "π": r"$\pi$", "ω": r"$\omega$",
        "λ": r"$\lambda$", "α": r"$\alpha$", "θ": r"$\theta$", "τ": r"$\tau$", "σ": r"$\sigma$",
        "Π": r"$\Pi$", "ℕ": r"$\mathbb{N}$", "ℤ": r"$\mathbb{Z}$", "ℚ": r"$\mathbb{Q}$",
        "Ω": r"$\Omega$", "Σ": r"$\Sigma$", "Φ": r"$\Phi$", "Ψ": r"$\Psi$", "φ": r"$\varphi$",
        "ψ": r"$\psi$", "κ": r"$\kappa$", "ℓ": r"$\ell$", "η": r"$\eta$", "≡": r"$\equiv$",
        "₀": r"\textsubscript{0}", "₁": r"\textsubscript{1}", "₂": r"\textsubscript{2}",
        "₃": r"\textsubscript{3}", "μ": r"$\mu$", "ν": r"$\nu$", "é": r"\'e", "ó": r"\'o",
        "⟨": r"$\langle$", "⟩": r"$\rangle$", "§": r"\S{}", "–": "--", "—": "---",
        "⊞": r"$\boxplus$", "⊕": r"$\oplus$", "Γ": r"$\Gamma$", "Δ": r"$\Delta$",
    }
    for u, rep in unicode_map.items():
        out = out.replace(u, rep)
    return out


def tex_code_break(s: str) -> str:
    esc = tex_escape(s)
    esc = esc.replace(":", r":\allowbreak{}").replace(r"\_", r"\_\allowbreak{}")
    esc = esc.replace(".", r".\allowbreak{}").replace("/", r"/\allowbreak{}")
    esc = re.sub(r"(?<!-)-(?!-)", lambda _m: r"-\allowbreak{}", esc)
    if len(s) >= 20:
        esc = re.sub(r"([a-z])([A-Z])", lambda m: m.group(1) + r"\allowbreak{}" + m.group(2), esc)
    return esc


def _tex_escape_breakable_prose(s: str) -> str:
    parts = re.split(r"(\s+)", s)
    out: list[str] = []
    for part in parts:
        if not part or part.isspace():
            out.append(part)
        elif ("_" in part or "/" in part or ("." in part and len(part) > 12)) or (len(part) >= 20 and re.search(r"[a-z][A-Z]", part)):
            out.append(tex_code_break(part))
        else:
            out.append(tex_escape(part))
    return "".join(out)


def _insert_code_breaks_raw(inner: str) -> str:
    s = re.sub(r"\\_(?!\\allowbreak)", lambda _m: r"\_\allowbreak{}", inner)
    s = re.sub(r"/(?!\\allowbreak)", lambda _m: r"/\allowbreak{}", s)
    s = re.sub(r":(?!\\allowbreak)", lambda _m: r":\allowbreak{}", s)
    s = re.sub(r"\.(?!\\allowbreak)", lambda _m: r".\allowbreak{}", s)
    s = re.sub(r"(?<!-)-(?!-)(?!\\allowbreak)", lambda _m: r"-\allowbreak{}", s)
    return s


def _make_texttt_breakable(tex: str) -> str:
    out: list[str] = []
    i, n, needle = 0, len(tex), r"\texttt{"
    while i < n:
        idx = tex.find(needle, i)
        if idx == -1:
            out.append(tex[i:])
            break
        out.append(tex[i:idx])
        j, depth = idx + len(needle), 1
        while j < n and depth > 0:
            if tex[j] == "\\" and j + 1 < n:
                j += 2
                continue
            if tex[j] == "{":
                depth += 1
            elif tex[j] == "}":
                depth -= 1
            j += 1
        if depth == 0:
            out.append(needle + _insert_code_breaks_raw(tex[idx + len(needle) : j - 1]) + "}")
            i = j
        else:
            out.append(tex[idx:])
            break
    return "".join(out)


def _break_theorem_header_slashes(tex: str) -> str:
    env_pat = re.compile(r"\\begin\{(?:theorem|proposition|lemma|definition|remark|problem|inlineclaim|conjecture|principle|counterexample)\}\[")
    out: list[str] = []
    i, n = 0, len(tex)
    while i < n:
        m = env_pat.search(tex, i)
        if not m:
            out.append(tex[i:])
            break
        out.append(tex[i : m.end()])
        j, bdepth, cdepth = m.end(), 1, 0
        while j < n and bdepth > 0:
            ch = tex[j]
            if ch == "\\" and j + 1 < n:
                j += 2
                continue
            if ch == "{":
                cdepth += 1
            elif ch == "}" and cdepth > 0:
                cdepth -= 1
            elif cdepth == 0:
                if ch == "[":
                    bdepth += 1
                elif ch == "]":
                    bdepth -= 1
            j += 1
        if bdepth == 0:
            segs = re.split(r"(\$[^$]*\$)", tex[m.end() : j - 1])
            fixed = [
                seg if seg.startswith("$") else re.sub(r"(?<!-)-(?!-)(?!\\allowbreak)", r"-\\allowbreak{}", re.sub(r"([A-Za-z])/([A-Za-z])", r"\1\\slash{}\2", seg))
                for seg in segs
            ]
            out.append("".join(fixed) + "]")
            i = j
        else:
            out.append(tex[m.end() :])
            break
    return "".join(out)


def polish_royal_octavo_tex(tex: str) -> str:
    tex = _make_texttt_breakable(tex)
    tex = tex.replace(r"}/\texttt{", r"}\slash{}\texttt{")
    tex = _break_theorem_header_slashes(tex)
    return tex


def node_cohort(kind: str) -> str:
    if kind in ("theorem", "proposition", "lemma", "corollary", "counterexample"):
        return "Cohort I"
    if kind in ("definition", "remark", "conjecture", "principle", "problem", "vol1_external", "vol2_external", "symbol"):
        return "Cohort II"
    if kind == "inline_claim":
        return "Cohort III"
    if kind in ("prose_block", "summary_table"):
        return "Cohort IV"
    return "Course Pack"


def expand_tex_macros(text: str, symbols: dict[str, str], nodes_meta: dict[str, dict[str, Any]], allowed_ids: set[str] | None = None) -> str:
    def _rep_sym(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in symbols:
            raise KeyError(f"Unknown symbol macro: {key}")
        return symbols[key]

    def _rep_ref(m: re.Match[str]) -> str:
        nid = m.group(1)
        if nid not in nodes_meta:
            raise KeyError(f"Unknown node reference: {nid}")
        if allowed_ids is not None and nid not in allowed_ids:
            return f"\\emph{{{tex_escape(nodes_meta[nid]['title'])}}} (full monograph)"
        return f"\\ref{{{nid}}}"

    out = SYM_RE.sub(_rep_sym, text)
    out = REF_RE.sub(_rep_ref, out)
    if allowed_ids is not None:
        def _filter_uses(m: re.Match[str]) -> str:
            kept = [x.strip() for x in m.group(2).split(",") if x.strip() and (x.strip() not in nodes_meta or x.strip() in allowed_ids)]
            return f"\\{m.group(1)}{{{','.join(kept)}}}" if kept else ""
        out = USES_PROVES_RE.sub(_filter_uses, out)
        out = RAW_REF_RE.sub(lambda m: f"\\emph{{{tex_escape(nodes_meta[m.group(1)]['title'])}}} (full monograph)" if (m.group(1) in nodes_meta and m.group(1) not in allowed_ids) else m.group(0), out)
    return out


def load_context() -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, str], dict[str, dict[str, Any]]]:
    manifest = tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    guardrails = tomllib.loads(GUARDRAILS_PATH.read_text(encoding="utf-8")).get("guardrail", [])
    con = duckdb.connect(str(DB_PATH), read_only=True)
    node_rows = con.execute("""
        SELECT id, kind, title, chapter, section, seq_order, axis, grounding_tier, formal_pkg, stratum,
               module, decl_names_json, expected_axioms_json, cert_path, spec_hash, body_hash,
               grounding_hash, taint_status, raw_json
        FROM nodes WHERE kind NOT IN ('work_item', 'pub_target') ORDER BY seq_order, id
    """).fetchall()
    sym_rows = con.execute("SELECT macro_key, latex_macro FROM symbols").fetchall()
    rec_rows = con.execute("SELECT node_id, stratum, actual_axioms_json, cert_sha256, verified_at_utc, passed FROM verification_receipts").fetchall()
    cg_rows = con.execute("SELECT node_id, cohort, primary_category, blueprint_tier, characterization_types_json, witness_scope, dual_pillars_json, grounding_hash FROM claim_groundings").fetchall()
    pp_rows = con.execute("SELECT src_id, dst_id, metadata_json FROM edges WHERE fiber = 'prose_paraphrase' ORDER BY dst_id, src_id").fetchall()
    con.close()

    symbols = {k: v for k, v in sym_rows}
    receipts = {nid: {"stratum": st, "actual_axioms": json.loads(ax), "cert_sha256": csha, "verified_at_utc": ts, "passed": passed} for nid, st, ax, csha, ts, passed in rec_rows}
    groundings = {nid: {"cohort": coh, "primary_category": pcat, "blueprint_tier": btier, "characterization_types": json.loads(ct), "witness_scope": ws, "dual_pillars": json.loads(dp), "grounding_hash": gh} for nid, coh, pcat, btier, ct, ws, dp, gh in cg_rows}
    pp_by_consumer: dict[str, list[dict[str, Any]]] = {}
    for src_id, dst_id, meta_raw in pp_rows:
        meta = json.loads(meta_raw)
        pp_by_consumer.setdefault(dst_id, []).append({"target_id": src_id, "locked_spec_hash": meta.get("locked_spec_hash", ""), "scope_note": meta.get("scope_note", "")})

    nodes_meta: dict[str, dict[str, Any]] = {}
    for row in node_rows:
        nid, kind, title, ch, sec, seq, axis, gtier, fpkg, stratum, mod, djson, axjson, cpath, sh, bh, gh, tstat, raw_s = row
        raw_obj = json.loads(raw_s)
        g_info = groundings.get(nid) or {
            "cohort": node_cohort(kind),
            "primary_category": raw_obj.get("grounding", {}).get("primary_category", "Standard definition"),
            "blueprint_tier": raw_obj.get("grounding", {}).get("blueprint_tier", "none"),
            "characterization_types": raw_obj.get("grounding", {}).get("characterization_types", []),
            "witness_scope": raw_obj.get("grounding", {}).get("witness_scope", ""),
            "dual_pillars": raw_obj.get("grounding", {}).get("dual_pillars", []),
            "grounding_hash": gh,
        }
        nodes_meta[nid] = {
            "id": nid, "kind": kind, "cohort": g_info["cohort"], "title": title, "chapter": ch, "section": sec,
            "seq_order": seq, "axis": axis, "grounding_tier": gtier, "formal_pkg": fpkg, "stratum": stratum,
            "module": mod, "decl_names": json.loads(djson), "expected_axioms": json.loads(axjson),
            "cert_path": cpath, "spec_hash": sh, "body_hash": bh, "grounding_hash": gh, "taint_status": tstat,
            "grounding": g_info, "prose_paraphrase_in": pp_by_consumer.get(nid, []), "raw": raw_obj,
        }
    return manifest, guardrails, nodes_meta, symbols, receipts


def render_node_tex(node: dict[str, Any], symbols: dict[str, str], nodes_meta: dict[str, dict[str, Any]], allowed_ids: set[str] | None = None, emit_index: bool = False) -> str:
    body = node["raw"].get("body", {})
    expanded_tex = polish_royal_octavo_tex(expand_tex_macros(body.get("tex", "").strip(), symbols, nodes_meta, allowed_ids))
    bp_tier = node.get("grounding", {}).get("blueprint_tier", "")
    if emit_index and body.get("index_entries"):
        idx_cmds = [f"\\index{{{SYM_RE.sub(lambda m: symbols.get(m.group(1), m.group(0)), str(e).strip())}}}%" for e in body["index_entries"] if str(e).strip()]
        if idx_cmds:
            idx_block = "\n".join(idx_cmds)
            tex_lines = expanded_tex.splitlines()
            inserted = False
            for pos, ln in enumerate(tex_lines):
                if r"\label{" in ln:
                    tex_lines.insert(pos + 1, idx_block)
                    inserted = True
                    break
            expanded_tex = "\n".join(tex_lines) if inserted else (idx_block + "\n" + expanded_tex)

    lines: list[str] = []
    if node["formal_pkg"] == "mathlib_vol3":
        decls = ", ".join(node["decl_names"])
        color_macro, label = STRATUM_STYLES[node["stratum"]]
        if bp_tier == "lean_witness":
            lines.extend([f"\\lean{{{decls}}}\\leanwitness", f"\\stratumbadge{{{color_macro}}}{{{label} [Witness]}}", f"\\formalrefline{{Lean 4 Witness}}{{{tex_code_break(decls)}}}"])
        else:
            lines.extend([f"\\lean{{{decls}}}\\leanok", f"\\stratumbadge{{{color_macro}}}{{{label}}}", f"\\formalrefline{{Lean 4}}{{{tex_code_break(decls)}}}"])
    lines.append(expanded_tex)
    return "\n".join(lines).strip()


def resolve_tex_error(tex_map_name: str, line: int) -> str | None:
    mp = SOURCEMAPS_DIR / tex_map_name
    if not mp.exists():
        return None
    for iv in json.loads(mp.read_text(encoding="utf-8")).get("intervals", []):
        if iv["start_line"] <= line <= iv["end_line"]:
            return iv["node_id"]
    return None


def emit_monograph(manifest: dict[str, Any], guardrails: list[dict[str, Any]], nodes_meta: dict[str, dict[str, Any]], symbols: dict[str, str]) -> Path:
    BUILD_TEX_DIR.mkdir(parents=True, exist_ok=True)
    SOURCEMAPS_DIR.mkdir(parents=True, exist_ok=True)
    main_ids = [nid for nid, _ in sorted(nodes_meta.items(), key=lambda kv: (kv[1].get("seq_order", 1000), kv[0]))]
    title, subtitle, author, location = manifest["working_title"], manifest["working_subtitle"], manifest["author"], manifest["location"]
    v1_doi, v2_doi = str(manifest["vol1_concept_doi"]).strip(), str(manifest["vol2_concept_doi"]).strip()
    lines: list[str] = [
        r"\documentclass[10pt,twoside,openright]{book}",
        r"\input{preamble_vol3}",
        f"\\title{{{title}: {subtitle}}}",
        f"\\author{{{author}}}",
        f"\\hypersetup{{pdftitle={{{title} --- {subtitle}}},pdfauthor={{{author}}}}}",
        "", r"\begin{document}", r"\frontmatter", r"\setcounter{secnumdepth}{-1}", "",
        r"\thispagestyle{empty}", r"\vspace*{0.24\textheight}", r"\begin{center}",
        f"  {{\\LARGE\\bfseries {title}\\par}}", r"  \vspace{0.45em}",
        f"  {{\\large\\itshape\\color{{CRMBlue}} {subtitle}\\par}}", r"\end{center}",
        r"\cleardoublepage", "",
        r"\thispagestyle{empty}", r"{\centering", r"  \vspace*{0.14\textheight}",
        r"  {\Huge\bfseries Categorical Reverse Mathematics\par}", r"  \vspace{0.55em}",
        r"  {\Large\scshape\color{CRMBlue} Volume~III\par}", r"  \vspace{1.0em}",
        r"  {\color{CRMBlue}\noindent\rule{\textwidth}{0.8pt}}\par", r"  \vspace{1.0em}",
        f"  {{\\LARGE\\itshape\\color{{CRMBlue}} {subtitle}\\par}}", r"  \vfill",
        f"  {{\\large {author}\\par}}", r"  \vspace{0.35em}",
        f"  {{\\normalsize {location}\\par}}", r"  \vspace{0.6em}",
        f"  {{\\large {tex_escape(manifest['phase'])} (v{tex_escape(manifest['version'])}) \\quad|\\quad {tex_escape(manifest['citation_date'])}\\par}}",
        r"  \vspace*{0.05\textheight}\par}", r"\clearpage", "",
        r"\thispagestyle{empty}", r"\vspace*{\fill}",
        r"\begingroup\raggedright\scriptsize\setlength{\parskip}{0.15em}",
        f"\\textbf{{{title}: {subtitle}}}\\\\",
        f"By {author} ({location}). Licensed under CC BY 4.0.\\\\",
        f"Upstream Volume~I pin: \\texttt{{{tex_escape(manifest['vol1_pinned_head'])}}} (DOI \\href{{https://doi.org/{v1_doi}}}{{\\texttt{{{tex_escape(v1_doi)}}}}}).\\\\",
        f"Upstream Volume~II pin: \\texttt{{{tex_escape(manifest['vol2_pinned_head'])}}} (DOI \\href{{https://doi.org/{v2_doi}}}{{\\texttt{{{tex_escape(v2_doi)}}}}}).\\\\",
        r"Typeset in \LaTeXe\ via \texttt{pdfLaTeX} in Royal Octavo ($6.14\,\mathrm{in} \times 9.21\,\mathrm{in}$) with \texttt{HomotopyCRMVol3} Lean~4 and Four \texttt{WO-006} Red-Teaming Gates (R1--R4).",
        r"\endgroup\clearpage", "", r"\tableofcontents", "",
        r"\mainmatter", r"\setcounter{secnumdepth}{2}", "",
    ]
    intervals: list[dict[str, Any]] = []
    cur_ch, cur_sec = None, None
    for nid in main_ids:
        node = nodes_meta[nid]
        chap, sec = str(node.get("chapter", "")), str(node.get("section", ""))
        if chap and chap != cur_ch and chap in CHAPTER_HEADERS:
            lines.extend(CHAPTER_HEADERS[chap])
            cur_ch, cur_sec = chap, None
        if sec and sec != cur_sec and sec in SECTION_TITLES:
            st, sl = SECTION_TITLES[sec]
            lines.extend([f"\\section{{{st}}}\\label{{{sl}}}", ""])
            cur_sec = sec
        rendered = render_node_tex(node, symbols, nodes_meta, emit_index=True)
        start_line = len(lines) + 1
        lines.append(f"% BEGIN_NODE {nid} [spec:{node['spec_hash'][:8]} body:{node['body_hash'][:8]}]")
        lines.extend(rendered.splitlines())
        lines.append(f"% END_NODE {nid}")
        intervals.append({"node_id": nid, "start_line": start_line, "end_line": len(lines), "spec_hash": node["spec_hash"], "body_hash": node["body_hash"]})
        lines.append("")

    def _guardrail_tex(lx: str) -> str:
        s = lx.strip()
        if s.startswith(r"\text{") and s.endswith("}") and s.count("{") == 1:
            return tex_escape(s[6:-1])
        s = s.replace(r"\neq ", r"\neq\allowbreak ").replace(r"\;\&\;", r"\;\&\;\allowbreak ")
        return f"${s}$"

    lines.extend([
        r"\appendix",
        r"\chapter{Cross-Volume Precision Guardrails}\label{app:guardrails}",
        r"Volume~III enforces ten cross-volume precision guardrails carried forward from Volumes~I--II and expanded for Proof-Level 2-CRM and ATG benchmarks:",
        r"{\raggedright\begin{enumerate}[leftmargin=2.0em]",
    ])
    for g in guardrails:
        lines.append(f"  \\item \\textbf{{{tex_escape(g['title'])}:}} {_guardrail_tex(g['latex'])} ({tex_escape(g['statement'])})")
    lines.extend([r"\end{enumerate}}", "", r"\backmatter", r"{\raggedright\sloppy", r"\bibliographystyle{plain}", r"\bibliography{references_vol3}", r"}", r"\printindex", r"\end{document}", ""])

    out_tex = BUILD_TEX_DIR / "crm_vol3_monograph.tex"
    out_tex.write_text("\n".join(lines), encoding="utf-8")
    (SOURCEMAPS_DIR / "monograph.tex.map.json").write_text(json.dumps({"tex_file": str(out_tex.relative_to(REPO_ROOT)), "intervals": intervals}, indent=2) + "\n", encoding="utf-8")
    return out_tex


def _load_decl_ownership() -> list[tuple[str, str, str]]:
    if not DB_PATH.exists():
        return []
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows = con.execute("SELECT decl_or_cert, node_id, ownership_kind FROM decl_ownership ORDER BY node_id, decl_or_cert").fetchall()
    con.close()
    return [(r[0], r[1], r[2]) for r in rows]


def emit_claims_ledger(manifest: dict[str, Any], guardrails: list[dict[str, Any]], nodes_meta: dict[str, dict[str, Any]], receipts: dict[str, dict[str, Any]], audit_report: dict[str, Any] | None = None) -> Path:
    BUILD_TEX_DIR.mkdir(parents=True, exist_ok=True)
    audit_by_id = {n["id"]: n for n in (audit_report or {}).get("nodes", [])}
    decl_rows = _load_decl_ownership()
    all_nodes = sorted(nodes_meta.values(), key=lambda x: (x.get("seq_order", 1000), x["id"]))
    cohort_i = [n for n in all_nodes if n["cohort"] == "Cohort I"]
    cohort_ii = [n for n in all_nodes if n["cohort"] == "Cohort II"]
    cohort_iii = [n for n in all_nodes if n["cohort"] == "Cohort III"]
    cohort_iv = [n for n in all_nodes if n["cohort"] == "Cohort IV"]

    def _st_tex(st: str) -> str:
        return f"\\textcolor{{{STRATUM_STYLES[st][0]}}}{{\\textbf{{{st}}}}}" if st in STRATUM_STYLES else r"\texttt{none}"

    def _pillars(n: dict[str, Any]) -> str:
        ps = n["grounding"].get("dual_pillars", [])
        if not ps:
            return r"\emph{none}"
        return "; ".join(
            (
                f"\\textbf{{external\\_cite}}: \\cite{{{p['ref']}}}"
                if p.get("kind") == "external_cite"
                else f"\\textbf{{{tex_escape(p.get('kind',''))}}}: \\texttt{{{tex_code_break(p.get('ref',''))}}}"
            )
            + (f" ({tex_code_break(p['locator'])})" if p.get("locator") else "")
            for p in ps
        )

    lines: list[str] = [
        r"\documentclass[10pt,twoside,openany]{book}",
        r"\input{preamble_vol3}",
        r"\title{Categorical Reverse Mathematics --- Volume~III: Master Claims \& Grounding Ledger}",
        f"\\author{{{manifest['author']}}}",
        r"\begin{document}", r"\frontmatter", r"\thispagestyle{empty}", r"\vspace*{0.12\textheight}",
        r"\begin{center}",
        r"  {\LARGE\bfseries Categorical Reverse Mathematics --- Volume~III\par}", r"  \vspace{0.4em}",
        r"  {\large\itshape\color{CRMBlue} Four-Part Master Claims, Gate~R2 Inhabitation Witnesses, and Four-Color Stratum Ledger\par}",
        r"  \vspace{0.8em}",
        f"  {{\\normalsize {tex_escape(manifest['author'])} \\quad|\\quad {tex_escape(manifest['phase'])} (v{tex_escape(manifest['version'])}, {tex_escape(manifest['citation_date'])})\\par}}",
        r"\end{center}", r"\clearpage", r"\mainmatter", r"\setcounter{secnumdepth}{2}",
        r"\chapter{Master Claims and Grounding Ledger}\label{ch:ledger}",
        r"Compiled deterministically from \texttt{build/vol3.duckdb} with dual upstream pins (Volumes~I--II), Four \texttt{WO-006} Red-Teaming Gates (R1--R4), and mandatory Gate~R2 \texttt{\_inhabited} witnesses.",
        "",
        r"\section{Part I: Cohort I Formal Results}\label{sec:ledger-part1}",
        r"{\scriptsize\setlength{\tabcolsep}{2.3pt}\renewcommand{\arraystretch}{1.15}",
        r"\begin{xltabular}{\textwidth}{@{}P{0.23\textwidth}P{0.17\textwidth}P{0.20\textwidth}YP{0.10\textwidth}@{}}",
        r"\caption{Cohort I Formal Theorems, Propositions, and Counterexamples (with Gate~R2 witnesses).}\label{tab:ledger-cohort1}\\",
        r"\toprule \textbf{Node ID} & \textbf{Category / Tier} & \textbf{Stratum \& Axioms} & \textbf{Pillars \& Gate~R2 Witness} & \textbf{Status} \\ \midrule \endfirsthead",
        r"\toprule \textbf{Node ID} & \textbf{Category / Tier} & \textbf{Stratum \& Axioms} & \textbf{Pillars \& Gate~R2 Witness} & \textbf{Status} \\ \midrule \endhead",
        r"\bottomrule \endfoot",
    ]
    for n in cohort_i:
        arec = audit_by_id.get(n["id"]) or receipts.get(n["id"])
        axs = arec.get("actual_axioms", n["expected_axioms"]) if arec else n["expected_axioms"]
        ax_str = r"\texttt{[]}" if not axs else r"\texttt{" + tex_code_break(", ".join(axs)) + "}"
        inh = n["raw"].get("spec", {}).get("inhabitation_decls", [])
        inh_tex = " \\emph{R2:} \\texttt{" + tex_code_break(", ".join(inh)) + "}" if inh else ""
        g = n["grounding"]
        lines.append(f"\\texttt{{{tex_code_break(n['id'])}}} & {tex_escape(g['primary_category'])} / \\texttt{{{tex_code_break(g['blueprint_tier'])}}} & {_st_tex(n['stratum'])} ({ax_str}; \\texttt{{{n['spec_hash'][:8]}}}) & {_pillars(n)}.{inh_tex} & \\texttt{{{tex_escape(n['taint_status'])}}} \\\\")
    lines.extend([r"\end{xltabular}}", "", r"\section{Part II: Cohort II Definitions, Symbols \& Upstream Contracts}\label{sec:ledger-part2}",
        r"{\scriptsize\setlength{\tabcolsep}{2.3pt}\renewcommand{\arraystretch}{1.15}",
        r"\begin{xltabular}{\textwidth}{@{}P{0.23\textwidth}P{0.17\textwidth}P{0.16\textwidth}YP{0.10\textwidth}@{}}",
        r"\caption{Cohort II Framework Definitions, Symbols, and Pinned Vol.~I/II Contracts.}\label{tab:ledger-cohort2}\\",
        r"\toprule \textbf{Node ID} & \textbf{Kind \& Category} & \textbf{Tier / Stratum} & \textbf{Pillars / Exports \& Spec8} & \textbf{Status} \\ \midrule \endfirsthead",
        r"\toprule \textbf{Node ID} & \textbf{Kind \& Category} & \textbf{Tier / Stratum} & \textbf{Pillars / Exports \& Spec8} & \textbf{Status} \\ \midrule \endhead",
        r"\bottomrule \endfoot",
    ])
    for n in cohort_ii:
        g = n["grounding"]
        det = f"\\texttt{{{n['spec_hash'][:8]}}}/\\texttt{{{n['body_hash'][:8]}}} --- "
        det += ("Exports: " + ", ".join(f"\\texttt{{{tex_code_break(e['key'])}}}" for e in n["raw"].get("spec", {}).get("exports", []))) if n["kind"] == "symbol" else _pillars(n)
        lines.append(f"\\texttt{{{tex_code_break(n['id'])}}} & \\texttt{{{tex_escape(n['kind'])}}}; {tex_escape(g['primary_category'])} & \\texttt{{{tex_code_break(g['blueprint_tier'])}}} / {_st_tex(n['stratum'])} & {det} & \\texttt{{{tex_escape(n['taint_status'])}}} \\\\")
    lines.extend([r"\end{xltabular}}", "", r"\section{Part III: Cohort III Atomic Inline Claims}\label{sec:ledger-part3}",
        r"{\scriptsize\setlength{\tabcolsep}{2.3pt}\renewcommand{\arraystretch}{1.15}",
        r"\begin{xltabular}{\textwidth}{@{}P{0.24\textwidth}P{0.15\textwidth}P{0.19\textwidth}YP{0.10\textwidth}@{}}",
        r"\caption{Cohort III External Literature Benchmarks (Neutral Scoping).}\label{tab:ledger-cohort3}\\",
        r"\toprule \textbf{Node ID} & \textbf{Category} & \textbf{Characterizations} & \textbf{Verified Citations \& Locators} & \textbf{Status} \\ \midrule \endfirsthead",
        r"\toprule \textbf{Node ID} & \textbf{Category} & \textbf{Characterizations} & \textbf{Verified Citations \& Locators} & \textbf{Status} \\ \midrule \endhead",
        r"\bottomrule \endfoot",
    ])
    for n in cohort_iii:
        g = n["grounding"]
        lines.append(f"\\texttt{{{tex_code_break(n['id'])}}} & {tex_escape(g['primary_category'])} & {tex_escape(', '.join(g['characterization_types']))} & {_pillars(n)} & \\texttt{{{tex_escape(n['taint_status'])}}} \\\\")
    lines.extend([r"\end{xltabular}}", "", r"\section{Part IV: Cohort IV Paraphrase Lock Matrix}\label{sec:ledger-part4}",
        r"{\scriptsize\setlength{\tabcolsep}{2.3pt}\renewcommand{\arraystretch}{1.15}",
        r"\begin{xltabular}{\textwidth}{@{}P{0.21\textwidth}P{0.23\textwidth}P{0.16\textwidth}YP{0.10\textwidth}@{}}",
        r"\caption{Cohort IV Spec-Hash Paraphrase Lock Matrix.}\label{tab:ledger-cohort4}\\",
        r"\toprule \textbf{Container} & \textbf{Target Claim} & \textbf{Locked / Actual} & \textbf{Scope Note} & \textbf{Match} \\ \midrule \endfirsthead",
        r"\toprule \textbf{Container} & \textbf{Target Claim} & \textbf{Locked / Actual} & \textbf{Scope Note} & \textbf{Match} \\ \midrule \endhead",
        r"\bottomrule \endfoot",
    ])
    for n in cohort_iv:
        for e in n.get("prose_paraphrase_in", []):
            tid, lh = e["target_id"], e["locked_spec_hash"]
            ah = nodes_meta[tid]["spec_hash"] if tid in nodes_meta else ""
            lines.append(f"\\texttt{{{tex_code_break(n['id'])}}} & \\texttt{{{tex_code_break(tid)}}} & \\texttt{{{lh[:8]}}} / \\texttt{{{ah[:8]}}} & {_tex_escape_breakable_prose(e.get('scope_note',''))} & \\texttt{{{'LOCKED' if lh == ah and lh else 'MISMATCH'}}} \\\\")
    lines.extend([r"\end{xltabular}}", "", r"\section{Part V: Census \& Disjoint Declaration Summary}\label{sec:ledger-part5}",
        r"{\scriptsize\setlength{\tabcolsep}{3pt}\renewcommand{\arraystretch}{1.15}",
        r"\begin{xltabular}{\textwidth}{@{}P{0.24\textwidth}P{0.34\textwidth}P{0.09\textwidth}Y@{}}",
        r"\caption{Census by Cohort, Grounding Category, Stratum, and Declaration Ownership.}\label{tab:ledger-census}\\",
        r"\toprule \textbf{Dimension} & \textbf{Bucket} & \textbf{Count} & \textbf{Notes} \\ \midrule \endfirsthead",
        r"\toprule \textbf{Dimension} & \textbf{Bucket} & \textbf{Count} & \textbf{Notes} \\ \midrule \endhead",
        r"\bottomrule \endfoot",
    ])
    cc, sc = Counter(n["cohort"] for n in all_nodes), Counter(n["stratum"] for n in all_nodes)
    for cname in ("Cohort I", "Cohort II", "Cohort III", "Cohort IV"):
        lines.append(f"Cohort & {cname} & {cc.get(cname, 0)} & --- \\\\")
    lines.append(f"\\textbf{{Total Core Nodes}} & \\textbf{{All Cohorts}} & \\textbf{{{len(all_nodes)}}} & CLEAN={sum(1 for n in all_nodes if n['taint_status']=='CLEAN')} \\\\")
    lines.append(r"\midrule")
    for st in ("emerald", "amber", "crimson", "none"):
        lines.append(f"Stratum & {_st_tex(st)} & {sc.get(st, 0)} & --- \\\\")
    lines.append(f"\\midrule\nDeclaration Ownership & Unique Lean 4 Declarations & {len(decl_rows)} & 1-to-1 disjoint in \\texttt{{{tex_code_break('decl_ownership')}}} \\\\")
    def _guardrail_tex_l(lx: str) -> str:
        s = lx.strip()
        if s.startswith(r"\text{") and s.endswith("}") and s.count("{") == 1:
            return tex_escape(s[6:-1])
        s = s.replace(r"\neq ", r"\neq\allowbreak ").replace(r"\;\&\;", r"\;\&\;\allowbreak ")
        return f"${s}$"
    lines.extend([r"\end{xltabular}}", "", r"\section{Cross-Volume Guardrail Register}", r"{\raggedright\begin{itemize}[leftmargin=1.5em]"])
    for g in guardrails:
        lines.append(f"  \\item \\textbf{{{tex_escape(g['id'])}:}} {_guardrail_tex_l(g['latex'])}")
    lines.extend([r"\end{itemize}}", r"{\raggedright\sloppy", r"\bibliographystyle{plain}", r"\bibliography{references_vol3}", r"}", r"\end{document}", ""])

    out_tex = BUILD_TEX_DIR / "crm_vol3_claims_ledger.tex"
    out_tex.write_text("\n".join(lines), encoding="utf-8")
    return out_tex


def main() -> int:
    manifest, guardrails, nodes_meta, symbols, receipts = load_context()
    audit_path = REPO_ROOT / "logs" / "audit_env.json"
    audit_report = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.exists() else None
    mono = emit_monograph(manifest, guardrails, nodes_meta, symbols)
    ledger = emit_claims_ledger(manifest, guardrails, nodes_meta, receipts, audit_report)
    print(f"EMIT_TEX_OK monograph={mono.relative_to(REPO_ROOT)} ledger={ledger.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

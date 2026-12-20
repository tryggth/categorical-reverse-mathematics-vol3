#!/usr/bin/env python3
"""Dual hypergraph & missing-touchstone miner over DuckDB `incidence_grids` (Volume III)."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "build" / "vol3.duckdb"
OUT_PATH = REPO_ROOT / "build" / "transversal_tomography.json"


def _minimalize_sets(sets: list[frozenset[str]]) -> list[frozenset[str]]:
    ordered = sorted(set(sets), key=lambda s: (len(s), sorted(s)))
    kept: list[frozenset[str]] = []
    for s in ordered:
        if not any(k.issubset(s) for k in kept):
            kept.append(s)
    return kept


def berge_minimal_hitting_sets(hyperedges: list[frozenset[str]]) -> list[frozenset[str]]:
    """Exact Berge incremental monotone Boolean hitting-set dualization."""
    if not hyperedges:
        return [frozenset()]
    if any(len(e) == 0 for e in hyperedges):
        return []
    transversals: list[frozenset[str]] = [frozenset()]
    for edge in _minimalize_sets(hyperedges):
        hit = [t for t in transversals if not t.isdisjoint(edge)]
        miss = [t for t in transversals if t.isdisjoint(edge)]
        if not miss:
            transversals = hit
            continue
        expanded = [t | {v} for t in miss for v in sorted(edge)]
        filtered = [cand for cand in expanded if not any(h.issubset(cand) for h in hit)]
        transversals = _minimalize_sets(hit + filtered)
    return sorted(transversals, key=lambda s: (len(s), sorted(s)))


def mine_single_grid(grid: dict[str, Any]) -> dict[str, Any]:
    probes = grid.get("probes", [])
    probe_ids = [p["id"] for p in probes]
    touchstones = grid.get("touchstones", [])
    implications = grid.get("implications", [])
    sat_map: dict[str, set[str]] = {t["id"]: set(t.get("sat", [])) for t in touchstones}
    k_ast_map: dict[str, int] = {t["id"]: max(1, int(t.get("k_ast", 1))) for t in touchstones}

    symptoms: list[dict[str, Any]] = []
    col_sigs = {pid: tuple(1 if pid in sat_map[t["id"]] else 0 for t in touchstones) for pid in probe_ids}
    for i, p1 in enumerate(probe_ids):
        for p2 in probe_ids[i + 1 :]:
            if col_sigs[p1] == col_sigs[p2]:
                symptoms.append({
                    "pair_kind": "probe_pair",
                    "items": [p1, p2],
                    "symptom_vectors": [{p1: 1, p2: 0}, {p1: 0, p2: 1}],
                })
    row_sigs = {t["id"]: tuple(1 if pid in sat_map[t["id"]] else 0 for pid in probe_ids) for t in touchstones}
    for i, t1 in enumerate(touchstones):
        for t2 in touchstones[i + 1 :]:
            if row_sigs[t1["id"]] == row_sigs[t2["id"]]:
                symptoms.append({"pair_kind": "touchstone_pair", "items": [t1["id"], t2["id"]]})

    cuts_by_t: dict[str, list[str]] = {t["id"]: [] for t in touchstones}
    for imp in implications:
        prems, concl = set(imp.get("premises", [])), imp["conclusion"]
        for t in touchstones:
            if prems.issubset(sat_map[t["id"]]) and concl not in sat_map[t["id"]]:
                cuts_by_t[t["id"]].append(imp["id"])
    sg_rows = []
    for t in touchstones:
        tid = t["id"]
        cuts, kast = len(cuts_by_t[tid]), k_ast_map[tid]
        frac = Fraction(cuts, kast)
        sg_rows.append({
            "touchstone_id": tid, "label": t.get("label", tid),
            "minimal_cuts": cuts, "k_ast": kast,
            "sg_exact": f"{frac.numerator}/{frac.denominator}",
            "sg_float": round(float(frac), 4),
            "cut_implications": cuts_by_t[tid],
        })
    sg_rows.sort(key=lambda r: (-r["sg_float"], r["k_ast"], r["touchstone_id"]))

    imp_results = []
    t_idx = {t["id"]: idx for idx, t in enumerate(touchstones)}
    for imp in implications:
        prems, concl = set(imp.get("premises", [])), imp["conclusion"]
        core_k = [t["id"] for t in touchstones if prems.issubset(sat_map[t["id"]]) and concl in sat_map[t["id"]]]
        defects_w = [t["id"] for t in touchstones if prems.issubset(sat_map[t["id"]]) and concl not in sat_map[t["id"]]]
        raw_cands = imp.get("candidates") or [p for p in probe_ids if p not in prems and p != concl]
        valid_cands = [p for p in raw_cands if all(p in sat_map[k] for k in core_k)]
        hyperedges_named = [{"defect": w, "refuted_candidates": [p for p in valid_cands if p not in sat_map[w]]} for w in defects_w]
        if not defects_w:
            regime, transversals, extents = "Vacuous / Already Valid", [], []
        else:
            raw_trans = berge_minimal_hitting_sets([frozenset(h["refuted_candidates"]) for h in hyperedges_named])
            extent_map: dict[tuple[str, ...], list[list[str]]] = {}
            for tr in raw_trans:
                ext = tuple(t["id"] for t in touchstones if tr.issubset(sat_map[t["id"]]))
                extent_map.setdefault(ext, []).append(sorted(tr))
            all_exts = [set(e) for e in extent_map]
            max_exts = {tuple(sorted(e, key=t_idx.__getitem__)) for e in all_exts if not any(e < o for o in all_exts)}
            transversals, extents = [], []
            for ext_tup, tr_list in sorted(extent_map.items(), key=lambda kv: (-len(kv[0]), kv[1][0])):
                if ext_tup in max_exts:
                    transversals.extend(tr_list)
                    extents.append({"extent": list(ext_tup), "generators": tr_list})
            if not extents:
                regime = "Provable Scotoma"
            elif len(extents) == 1:
                regime = "Unique Residuum (Singleton Reversal)" if max(len(g) for g in extents[0]["generators"]) == 1 else "Unique Residuum (Conjunctive Pincer)"
            else:
                regime = "Pareto Schism"
        imp_results.append({
            "id": imp["id"], "premises": imp.get("premises", []), "conclusion": concl,
            "description": imp.get("description", ""), "core_K": core_k, "defects_W": defects_w,
            "valid_candidate_probes": valid_cands, "hyperedges": hyperedges_named,
            "prime_transversals": transversals, "maximal_extents": extents, "regime": regime,
        })

    return {
        "grid_id": grid["grid_id"], "title": grid.get("title", grid["grid_id"]),
        "chapter": grid.get("chapter", ""), "file_path": grid["file_path"],
        "grid_hash": grid["grid_hash"], "probes": probes, "touchstones": touchstones,
        "specific_gravity": sg_rows, "implications": imp_results,
        "missing_touchstone_symptom_vectors": symptoms, "unseparated_pairs": len(symptoms),
    }


def main() -> int:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    rows = con.execute("SELECT grid_id, title, chapter, file_path, grid_hash, raw_json FROM incidence_grids ORDER BY grid_id").fetchall()
    con.close()
    grids_out = [mine_single_grid({**json.loads(r[5]), "grid_id": r[0], "title": r[1], "chapter": r[2], "file_path": r[3], "grid_hash": r[4]}) for r in rows]
    unsep_total = sum(g["unseparated_pairs"] for g in grids_out)
    report = {"schema": "vol3.transversal_tomography.v1", "grid_count": len(grids_out), "unseparated_pairs_total": unsep_total, "grids": grids_out}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"MINE_TRANSVERSALS_OK grids={len(grids_out)} unseparated_total={unsep_total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

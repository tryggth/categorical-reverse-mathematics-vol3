# Glass-Box Engineering & Red-Teaming Methodology (`PROCESS.md`)

Machine-checked dual-pin 5-fiber architecture powering *Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography* (`v0.5.0-ch04`).

## 1. Dual Immutable Upstream Pins

- **Volume I (`build/vol1_pin/`):** Pinned commit `61de48cd`, DOI `10.5281/zenodo.24238086`.
- **Volume II (`build/vol2_pin/`):** Pinned commit `f014d4ef`, DOI `10.5281/zenodo.25460784`.
- Verified completely offline by `scripts/fence_check.py --verify` (SHA-256 digests, `(st_mode & 0o222) == 0`, zero escaping symlinks).

## 2. Five-Fiber Acyclic Network (`build/vol3.duckdb`)

Total directed edges: `582` across `logical_dep` (168), `lean_dep` (54), `prose_paraphrase` (101), `notation` (117), and `curriculum` (142). External `vol1_external` / `vol2_external` boundary nodes have in-degree `0` on `logical_dep`/`lean_dep`.

## 3. Four Built-In `WO-006` Red-Teaming Gates (`R1`–`R4`)

1. **`Gate R1` (Forgetful Differential Audit -> `logs/redteam_r1_forgetful_diff.json`):** Compares each node's stripped skeleton `F(node)` (`[spec]`, `witness_scope`, `stratum`) against `[body].tex`, asserting zero undefined `{{sym:...}}` macros, zero unguarded universal over-claims violating `witness_scope`/neutrality, verified `OC-2` `geometric_cue` (`1..25` words, zero rhetorical filler) on every non-`symbol` core node, and 100% locked `prose_paraphrase` `spec_hash` parity.
2. **`Gate R2` (Mandatory `Σ₁` Premise-Inhabitation Witness + AST Anti-Triviality):** Every Cohort I formal node (`mathlib_vol3`, kinds `theorem`/`proposition`/`counterexample`/`lemma`/`corollary`) MUST declare at least one owned declaration ending in `_inhabited`, verified statically in `compile_db.py` and in `.olean` via `AuditEnv.lean` with `0` `sorry`, matching axiom stratum, and AST anti-triviality (`GATE_R2_TRIVIAL_WITNESS`: forbids bare trivial types `True`/`Bool`/`Nat`/`Int`/`Unit`/`PUnit`, forbids `Empty`/`PEmpty` in the type, and requires mentioning at least one primary non-`_inhabited` declaration owned by that node).
3. **`Gate R3` (Anti-Poisson-Bulging Statement Lock -> `logs/redteam_r3_poisson_lock.json`):** Under `gatekeeper.py --strict-spec`, any mutation to a previously locked `spec_hash` without a matching `(node_id, old_spec_hash, new_spec_hash, separating_touchstone, rationale)` entry in `manifest/basis_change_ledger.toml` fails immediately with `POISSON_BULGE_DETECTED`.
4. **`Gate R4` (Seamless Cumulative Obligation Sieve -> `logs/redteam_r4_obligation_sieve.json`):** Enforces `unused_structure_projections == []` (`Tomography.lean`), `unseparated_pairs == 0` (`mine_transversals.py`), `overfull_boxes == 0` across all `6/6` Royal Octavo PDFs, and `emit_ai_capsule.py --check` `PASS`.

## 4. Ten Precision Guardrails (`manifest/guardrails.toml`)

1. **`nom_not_iac` — Schanuel Nominal Topos Refutes Internal Choice:** In Schanuel's nominal topos Nom = Cont(Sym(N)), LEM holds while IAC, AC_omega, and Proj_1 all fail: Nom |= LEM and Nom |/= IAC.
2. **`ltt_eff_muchnik_meets` — Muchnik Meets in the Effective Topos Sublattice:** In the Lawvere-Tierney topology lattice LTT(Eff), non-trivial Muchnik meets strictly dominate the identity topology: j_{O_1} /\ j_{O_2} > id_Omega.
3. **`global_section_dc` — Global-Section Dependent Choice via Epic First Projection:** Global-section Dependent Choice (DC) is formulated via epic first projection pr_1 : R ->> X.
4. **`eltop_cic_vs_2ltt_univalence` — ElTop_infty Chosen Universes and CIC vs. External 2LTT Univalence:** Chosen cumulative hierarchies (S_n, u_n) in ElTop_infty are not equivalent to existential HasEnoughUniverses; global UIP collapses U^f into U^s and blocks Boolean univalence inside CIC, whereas 2LTT validates univalence externally in cSet/KernelArena.
5. **`weihrauch_vs_medvedev_tagging` — Weihrauch Single-Oracle Degrees vs. Medvedev Index-Tagged Residuals:** Non-Brouwerian Weihrauch single-oracle degrees W must never be conflated with index-tagged n^f Medvedev Brouwerian mass-problem residuals M, where explicit program tags restore principal least oracle sets.
6. **`geometric_1crm_principality_vs_2crm_pi3` — Geometric / j-Transparent 1-CRM Principality vs. Pi_3 and 2-CRM Antichains:** Geometric and j-transparent 1-CRM axioms admit principal least local operators, whereas non-transparent Pi_3 realizability formulas and proof-level 2-CRM witness translations generate non-principal upper-set quantale Pareto antichains.
7. **`nonopen_pi2_joins_vs_etale_giraud` — Non-Open Pi_2-Subtopos Joins vs. Etale Giraud Descent:** 1-conservative geometric surjections and non-open Pi_2-subtopos joins must not be conflated with etale Giraud descent or connected/hyperconnected 2-conservativity.
8. **`lax_comma_comonadic_vs_symmetric_pullback` — Directed Lax-Comma Descent vs. Collapsed Symmetric 2-Pullbacks:** Symmetric 2-pullbacks collapse on the four-point circle poset Q_Y; recovering Bool.not holonomy and the universal comonadic Giraud kernel ker(p^*) requires directed lax-comma descent (p downarrow p).
9. **`degree2_baer_vs_higher_bitorsors` — Untwisted Degree-2 Baer Sums vs. Higher Inner-Twisted Bitorsors:** Abelian untwisted degree-2 Baer sums (S_2 ~= Z/2Z) do not generalize naively to degree n >= 3, which require inner-twisted (Aut(U_2), Aut(U_1))-bitorsors and the coherent discriminant Disc(U) = Fr_n(U)/A_n.
10. **`atg_preprint_scientific_neutrality` — Scientific Neutrality on External [Alp26] / ATG Preprints:** External [Alp26] and ATG number-theoretic preprints are referenced strictly as preliminary external benchmarks; formal claims verify integral/spectral cut-rank and Smith invariants solely under explicit algebraic hypotheses without endorsing unrefereed number-theoretic claims.

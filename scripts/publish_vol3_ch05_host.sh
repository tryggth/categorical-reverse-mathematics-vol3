#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -d "$REPO_ROOT/build/lean_toolchain/bin" ]; then
  export PATH="$REPO_ROOT/build/lean_toolchain/bin:$PATH"
fi

mkdir -p logs

GH_REPO="tryggth/categorical-reverse-mathematics-vol3"
RELEASE_TAG="v0.6.0-ch05"
EXPECTED_STATE="[STATE: Vol III | Phase 5 | Active slice: Chapter 5 Complete — Degree-2 Baer Cohomology, Choice-Free Exp Splitting, Borromean BV4, & Diophantine Unwinding (v0.6.0-ch05) | Tainted nodes: 0]"

echo "==> Checking GitHub CLI authentication..."
gh auth status >/dev/null

echo "==> Verifying GitHub repository ${GH_REPO}..."
gh repo view "$GH_REPO" >/dev/null

echo "==> Step 1: Compile DB, mine transversals, sync GitHub milestones/issues, emit docs/Observatory/lean-export, and run strict publish gate..."
python3 scripts/compile_db.py
python3 scripts/mine_transversals.py
python3 scripts/sync_gh_issues.py --apply
python3 scripts/compile_db.py
python3 scripts/emit_public_docs.py
python3 scripts/emit_observatory.py --commit-branch gh-pages
python3 scripts/export_lean_branch.py
python3 scripts/gatekeeper.py --publish --strict-spec | tee logs/p5_gatekeeper_publish.log
python3 scripts/emit_observatory.py --commit-branch gh-pages
python3 scripts/emit_public_docs.py --check
python3 scripts/emit_ai_capsule.py --check
python3 scripts/fence_check.py --verify

ACTUAL_STATE="$(head -n 1 build/VOL3_SYNC_DIGEST.md)"
if [ "$ACTUAL_STATE" != "$EXPECTED_STATE" ]; then
  echo "ERROR: Unexpected VOL3_SYNC_DIGEST header:" >&2
  echo "  expected: $EXPECTED_STATE" >&2
  echo "  actual:   $ACTUAL_STATE" >&2
  exit 1
fi

EXPECTED_CAPSULE_LINE='- **Yoneda AI Capsule (`emit_ai_capsule.py --check`):** `PASS`'
if ! grep -Fq -- "$EXPECTED_CAPSULE_LINE" build/VOL3_SYNC_DIGEST.md; then
  echo "ERROR: Missing Yoneda AI Capsule PASS line in build/VOL3_SYNC_DIGEST.md" >&2
  exit 1
fi

if ! grep -Fq '"capsule_schema_version": "2.0-geometric-cue"' build/gh_pages/ai/CAPSULE_INDEX.json; then
  echo "ERROR: Missing capsule_schema_version 2.0-geometric-cue in build/gh_pages/ai/CAPSULE_INDEX.json" >&2
  exit 1
fi

if ! grep -Fq '"crimson_nodes": 0' logs/tomography_report.json; then
  echo "ERROR: Expected crimson_nodes: 0 in logs/tomography_report.json" >&2
  exit 1
fi

echo "==> Step 2: Stage tracked main files (including mathlib_vol3/lean-toolchain; excluding mathlib_vol3/.lake/, build/, and logs/)..."
git add \
  .gitignore \
  lean-toolchain \
  manifest.toml \
  manifest/ \
  nodes/ \
  tex/ \
  references_vol3.bib \
  scripts/ \
  mathlib_vol3/lean-toolchain \
  mathlib_vol3/lakefile.toml \
  mathlib_vol3/lake-manifest.json \
  mathlib_vol3/HomotopyCRM.lean \
  mathlib_vol3/Tomography.lean \
  mathlib_vol3/AuditEnv.lean \
  mathlib_vol3/HomotopyCRM/ \
  README.md \
  PROCESS.md \
  ROADMAP.md \
  CITATION.cff \
  llms.txt

if ! git diff --cached --quiet; then
  git commit -m "feat(ch05): open Part III / complete Chapter 5 (§§5.1-5.4) — degree-2 Baer proof cohomology, OC-3 choice-free exp splitting, Borromean BV4, & Diophantine involution unwinding (v0.6.0-ch05)"
fi

echo "==> Step 3: Create/verify annotated tag ${RELEASE_TAG}..."
if git show-ref --verify --quiet "refs/tags/${RELEASE_TAG}"; then
  TAG_COMMIT="$(git rev-parse "${RELEASE_TAG}^{commit}")"
  HEAD_COMMIT="$(git rev-parse HEAD)"
  if [ "$TAG_COMMIT" != "$HEAD_COMMIT" ]; then
    echo "ERROR: Tag ${RELEASE_TAG} points to ${TAG_COMMIT}, expected HEAD ${HEAD_COMMIT}" >&2
    exit 1
  fi
else
  git tag -a "$RELEASE_TAG" -m "Categorical Reverse Mathematics — Volume III: Chapter 5 Complete — Degree-2 Baer Cohomology, Choice-Free Exp Splitting, Borromean BV4, & Diophantine Unwinding (v0.6.0-ch05)"
fi

echo "==> Step 4: Push main, gh-pages, lean-export, and annotated tag ${RELEASE_TAG}..."
git push origin main gh-pages lean-export "refs/tags/${RELEASE_TAG}"

echo "==> Step 5: Publish GitHub Release ${RELEASE_TAG} with 7 Royal Octavo PDFs and Yoneda AI Capsule tarball (8 assets)..."
ASSETS=(
  "build/tex/crm_vol3_monograph.pdf"
  "build/tex/crm_vol3_claims_ledger.pdf"
  "build/tex/course_pack_ch01_witness_quantales_and_atg.pdf"
  "build/tex/course_pack_ch02_overlap_cocycles_and_dialectica.pdf"
  "build/tex/course_pack_ch03_conservativity_and_choice_scars.pdf"
  "build/tex/course_pack_ch04_lax_comma_and_comonadic_scars.pdf"
  "build/tex/course_pack_ch05_baer_cohomology_and_unwinding.pdf"
  "build/crm_vol3_yoneda_ai_capsule.tar.gz"
)
for f in "${ASSETS[@]}"; do
  if [ ! -f "$f" ]; then
    echo "ERROR: Missing release asset $f" >&2
    exit 1
  fi
done

RELEASE_TITLE="v0.6.0-ch05 — Categorical Reverse Mathematics — Volume III (Part III / Chapter 5 Complete)"
RELEASE_NOTES="Phase 5 release (v0.6.0-ch05) opening Part III and completing Chapter 5 (§§5.1–5.4) of Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography. Adds Hypergraph Matrix #6 (ch05_baer_borromean_diophantine_grid; grids=6, unseparated_total=0) and 11 additive Chapter 5 nodes including 5 new Lean 4 formal nodes across 3 modules (Degree2BaerProofCohomology: 417 lines, BorromeanTriadAndSockSimplicity: 363 lines, DiophantineInvolutionUnwinding: 373 lines; 4 Emerald [] axioms + 1 constructive Amber Choice-free [Quot.sound] node, crimson_nodes=0, unused_structure_projections=[]): pinned Vol. I Boffa twin torsor bridge, symbol registry, Part III / Chapter 5 roadmap, degree-2 Baer bitorsor isomorphism Isom(U_1,U_2) ~= U_1 + U_2 and Hilbert-24 self-cancellation, OC-3 universe-polymorphic quotient Baer exponential splitting (Quot.sound only, zero Classical.choice), Borromean BV_4 triple cancellation vs. odd 3-copy and rank-3 independent controls, Russell 2-sock atomic simplicity on H^1(BZ/2Z, Z/2Z) vs. V_4 stabilizer-parity obstruction, diagonal involution descent with off-diagonal Conf_2 gap-repulsion cardinality bounds vs. unbounded first-hit twin Delta_U height reversal to Sigma^0_1-LEM (OC-5), 6-citation Cohort III literature grounding, Open Problem 5.1 (auto-synced to GitHub Issues), and Table 5.1 (Course Pack #5 root). Preserves 0 spec_hash/body_hash/grounding_hash drift across all 54 locked Phase 0-4 core nodes (0 basis_change_ledger.toml entries); 65/65 core nodes CLEAN, 30/30 audited formal nodes passing (29 emerald [] + 1 constructive amber [Quot.sound], crimson=0, 383 disjoint Lean 4 declarations), 22/22 Cohort I AST Gate R2 witnesses PASS, 6 VERIFIED / 1 ACTIVE (Ch. 6) / 3 PLANNED work items, 7/7 pub_targets CLEAN, 7/7 Royal Octavo PDFs PASS (0 overfull, 0 BibTeX warnings, 0 undefined refs), 16/16 gh-pages URLs checked (0 dead), and deterministic Yoneda AI Capsule v2 (65 skeletons, 60 verified 1-25 word geometric_cue fields, Schema 2.0-geometric-cue)."

if gh release view "$RELEASE_TAG" --repo "$GH_REPO" >/dev/null 2>&1; then
  gh release upload "$RELEASE_TAG" "${ASSETS[@]}" --repo "$GH_REPO" --clobber
else
  gh release create "$RELEASE_TAG" \
    "${ASSETS[@]}" \
    --repo "$GH_REPO" \
    --target main \
    --title "$RELEASE_TITLE" \
    --notes "$RELEASE_NOTES"
fi

echo "PUBLISH_VOL3_CH05_HOST_OK repo=${GH_REPO} tag=${RELEASE_TAG} assets=${#ASSETS[@]}"

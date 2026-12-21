#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -d "$REPO_ROOT/build/lean_toolchain/bin" ]; then
  export PATH="$REPO_ROOT/build/lean_toolchain/bin:$PATH"
fi

mkdir -p logs

GH_REPO="tryggth/categorical-reverse-mathematics-vol3"
RELEASE_TAG="v0.2.0-ch01"
EXPECTED_STATE="[STATE: Vol III | Phase 1 | Active slice: Chapter 1 Complete — Hilbert-24 Truncation Dichotomy, Quantale Residuation, & j-Transparency (v0.2.0-ch01) | Tainted nodes: 0]"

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
python3 scripts/gatekeeper.py --publish --strict-spec | tee logs/p1_gatekeeper_publish.log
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

echo "==> Step 2: Stage tracked main files (excluding mathlib_vol3/.lake/, build/, and logs/)..."
git add \
  .gitignore \
  lean-toolchain \
  manifest.toml \
  manifest/ \
  nodes/ \
  tex/ \
  references_vol3.bib \
  scripts/ \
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
  git commit -m "feat(ch01): complete Chapter 1 (§§1.2-1.4) — Hilbert-24 truncation dichotomy, upper-set quantale residuation, & j-transparency boundary (v0.2.0-ch01)"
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
  git tag -a "$RELEASE_TAG" -m "Categorical Reverse Mathematics — Volume III: Chapter 1 Complete — Hilbert-24 Truncation Dichotomy, Quantale Residuation, & j-Transparency (v0.2.0-ch01)"
fi

echo "==> Step 4: Push main, gh-pages, lean-export, and annotated tag ${RELEASE_TAG}..."
git push origin main gh-pages lean-export "refs/tags/${RELEASE_TAG}"

echo "==> Step 5: Publish GitHub Release ${RELEASE_TAG} with 3 Royal Octavo PDFs and Yoneda AI Capsule tarball (4 assets)..."
ASSETS=(
  "build/tex/crm_vol3_monograph.pdf"
  "build/tex/crm_vol3_claims_ledger.pdf"
  "build/tex/course_pack_ch01_witness_quantales_and_atg.pdf"
  "build/crm_vol3_yoneda_ai_capsule.tar.gz"
)
for f in "${ASSETS[@]}"; do
  if [ ! -f "$f" ]; then
    echo "ERROR: Missing release asset $f" >&2
    exit 1
  fi
done

RELEASE_TITLE="v0.2.0-ch01 — Categorical Reverse Mathematics — Volume III (Chapter 1 Complete)"
RELEASE_NOTES="Phase 1 release (v0.2.0-ch01) completing Chapter 1 (§§1.1–1.4) of Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography. Adds Hypergraph Matrix #2 (ch01_truncation_and_transparency_grid; grids=2, unseparated_total=0) and 8 Chapter 1 leaf nodes across two new Emerald Lean 4 modules (WitnessTruncationBridge and QuantaleResiduationAndTransparency, strictly [] axioms, <= 450 lines/file, unused_structure_projections == []): pretopos witness bundles and (-1)-truncation, Hilbert-24 truncation uniqueness dichotomy with subterminal-target collapse (W_-) and 4-model Russell-sock gap (W_+), upper-set quantale Heyting residuation and enriched Kan pre-condition bounds with Chain2/Disc2 sharpness, geometric j-transparency principality vs. non-geometric Omega_5 schism (Nakata Guardrail 7), Makkai–Reyes/Johnstone/Maietti/Nakata/Kihara Cohort III grounding, Open Problem 1.1 (auto-synced to GitHub Issues), Chapter 1 closing synthesis, and Complete Chapter 1 Atlas (Table 1.2). Preserves 0 spec_hash drift across all 13 locked Phase 0 core nodes (0 basis_change_ledger.toml entries); 21/21 core nodes CLEAN, 10/10 formal nodes emerald ([] axioms, 108 disjoint Lean 4 declarations), 8/8 Cohort I Gate R2 witnesses PASS, 2 VERIFIED / 1 ACTIVE (Ch. 2) / 7 PLANNED work items, 7/7 pub_targets CLEAN, 3/3 Royal Octavo PDFs PASS (0 overfull, 0 BibTeX warnings, 0 undefined refs), and deterministic Yoneda AI Capsule (21 skeletons)."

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

echo "PUBLISH_VOL3_CH01_HOST_OK repo=${GH_REPO} tag=${RELEASE_TAG} assets=${#ASSETS[@]}"

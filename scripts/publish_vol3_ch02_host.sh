#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -d "$REPO_ROOT/build/lean_toolchain/bin" ]; then
  export PATH="$REPO_ROOT/build/lean_toolchain/bin:$PATH"
fi

mkdir -p logs

GH_REPO="tryggth/categorical-reverse-mathematics-vol3"
RELEASE_TAG="v0.3.0-ch02"
EXPECTED_STATE="[STATE: Vol III | Phase 2 | Active slice: Part I & Chapter 2 Complete — Overlap 1-Cocycles, 2-Chu-Dialectica, & Weihrauch-Medvedev Split (v0.3.0-ch02) | Tainted nodes: 0]"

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
python3 scripts/gatekeeper.py --publish --strict-spec | tee logs/p2_gatekeeper_publish.log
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
  git commit -m "feat(ch02): complete Part I & Chapter 2 (§§2.1-2.4) — overlap 1-cocycles, 2-Chu-Dialectica, & Weihrauch-Medvedev split (v0.3.0-ch02)"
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
  git tag -a "$RELEASE_TAG" -m "Categorical Reverse Mathematics — Volume III: Part I & Chapter 2 Complete — Overlap 1-Cocycles, 2-Chu-Dialectica, & Weihrauch-Medvedev Split (v0.3.0-ch02)"
fi

echo "==> Step 4: Push main, gh-pages, lean-export, and annotated tag ${RELEASE_TAG}..."
git push origin main gh-pages lean-export "refs/tags/${RELEASE_TAG}"

echo "==> Step 5: Publish GitHub Release ${RELEASE_TAG} with 4 Royal Octavo PDFs and Yoneda AI Capsule tarball (5 assets)..."
ASSETS=(
  "build/tex/crm_vol3_monograph.pdf"
  "build/tex/crm_vol3_claims_ledger.pdf"
  "build/tex/course_pack_ch01_witness_quantales_and_atg.pdf"
  "build/tex/course_pack_ch02_overlap_cocycles_and_dialectica.pdf"
  "build/crm_vol3_yoneda_ai_capsule.tar.gz"
)
for f in "${ASSETS[@]}"; do
  if [ ! -f "$f" ]; then
    echo "ERROR: Missing release asset $f" >&2
    exit 1
  fi
done

RELEASE_TITLE="v0.3.0-ch02 — Categorical Reverse Mathematics — Volume III (Part I & Chapter 2 Complete)"
RELEASE_NOTES="Phase 2 release (v0.3.0-ch02) completing Part I & Chapter 2 (§§2.1–2.4) of Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography. Adds Hypergraph Matrix #3 (ch02_cocycle_dialectica_weihrauch_grid; grids=3, unseparated_total=0) and 11 additive Chapter 2 nodes including 5 new Emerald Lean 4 formal nodes across 3 modules (OverlapCocycleObstruction: 407 lines, TwoChuDialecticaUnwinding: 307 lines, WeihrauchMedvedevBifurcation: 408 lines; all [] axioms, unused_structure_projections == []): pinned Vol. II Kihara-Maschio-Trotta LTT duality contract, symbol registry, Chapter 2 roadmap, two-cover local gauge sheaf and overlap 1-cocycle, gluing exactness iff 1-coboundary with Russell-sock local-gauge rigidity (W_+) and restricted/disjoint controls (W_-), Kripke-monotone 2-Chu-Dialectica witness system and WitnessCat enrichment, monoidal-closed tensor-hom currying adjunction and diagonal contraction cost dichotomy, Medvedev Brouwerian residual and tagged binary meet (W_-) vs. single-call Weihrauch non-idempotence (LPO_1 <_W LPO_1 x_W LPO_1) and Higuchi-Pauly non-existence of a minimal residuum (W_+), 10-citation Cohort III literature grounding, Open Problem 2.1 (auto-synced to GitHub Issues), and Table 2.1 (Course Pack #2 root). Preserves 0 spec_hash drift across all 21 locked Phase 0–1 core nodes (0 basis_change_ledger.toml entries); 32/32 core nodes CLEAN, 15/15 formal nodes emerald ([] axioms, 177 disjoint Lean 4 declarations), 11/11 Cohort I Gate R2 witnesses PASS, 3 VERIFIED / 1 ACTIVE (Ch. 3) / 6 PLANNED work items, 7/7 pub_targets CLEAN, 4/4 Royal Octavo PDFs PASS (0 overfull, 0 BibTeX warnings, 0 undefined refs), 13/13 gh-pages URLs checked (0 dead), and deterministic Yoneda AI Capsule (32 skeletons)."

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

echo "PUBLISH_VOL3_CH02_HOST_OK repo=${GH_REPO} tag=${RELEASE_TAG} assets=${#ASSETS[@]}"

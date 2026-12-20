#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -d "$REPO_ROOT/build/lean_toolchain/bin" ]; then
  export PATH="$REPO_ROOT/build/lean_toolchain/bin:$PATH"
fi

mkdir -p logs

GH_REPO="tryggth/categorical-reverse-mathematics-vol3"
RELEASE_TAG="v0.1.0-p0"
EXPECTED_STATE="[STATE: Vol III | Phase 0 | Active slice: 2-CRM Pipeline, R1-R4 Gates, Witness Quantale, & ATG Pocket Slice Complete (v0.1.0-p0) | Tainted nodes: 0]"

echo "==> Checking GitHub CLI authentication..."
gh auth status >/dev/null

echo "==> Ensuring GitHub repository ${GH_REPO} exists..."
if ! gh repo view "$GH_REPO" >/dev/null 2>&1; then
  gh repo create "$GH_REPO" --public \
    --description "Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography (Lean 4, 2-CRM, R1-R4 gates, Yoneda AI Capsule)"
fi

if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "https://github.com/${GH_REPO}.git"
fi

echo "==> Step 1: Compile DB, mine transversals, sync GitHub milestones/issues, emit docs/Observatory/lean-export, and run strict publish gate..."
python3 scripts/compile_db.py
python3 scripts/mine_transversals.py
python3 scripts/sync_gh_issues.py --apply
python3 scripts/compile_db.py
python3 scripts/emit_public_docs.py
python3 scripts/emit_observatory.py --commit-branch gh-pages
python3 scripts/export_lean_branch.py
python3 scripts/gatekeeper.py --publish --strict-spec | tee logs/p0_gatekeeper_publish.log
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
  git commit -m "feat(p0): bootstrap Categorical Reverse Mathematics Vol. III (2-CRM), R1-R4 red-team gates, Yoneda AI Capsule, witness quantales, and ATG cut-rank slice (v0.1.0-p0)"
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
  git tag -a "$RELEASE_TAG" -m "Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography (v0.1.0-p0 — Phase 0 Complete)"
fi

echo "==> Step 4: Push main, gh-pages, lean-export, and annotated tag ${RELEASE_TAG}..."
git push origin main gh-pages lean-export "refs/tags/${RELEASE_TAG}"

echo "==> Step 5: Enable GitHub Pages on gh-pages and add repository discovery topics..."
gh api -X POST "repos/${GH_REPO}/pages" -f 'source[branch]=gh-pages' -f 'source[path]=/' >/dev/null 2>&1 \
  || gh api -X PUT "repos/${GH_REPO}/pages" -f 'source[branch]=gh-pages' -f 'source[path]=/' >/dev/null

gh repo edit "$GH_REPO" \
  --add-topic lean4,mathlib4,formal-mathematics,category-theory,topos-theory,quantales,proof-tomography,reverse-mathematics,llms-txt,croissant-ml

echo "==> Step 6: Publish GitHub Release ${RELEASE_TAG} with 3 Royal Octavo PDFs and Yoneda AI Capsule tarball (4 assets)..."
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

RELEASE_TITLE="v0.1.0-p0 — Categorical Reverse Mathematics — Volume III (Phase 0 Complete)"
RELEASE_NOTES="Phase 0 vertical slice (v0.1.0-p0, hardened with AST Gate R2, Claim #9 exact 4-relation signature, W_{-,inf}/W_{-,1}/W_{-,2} sharpness, and Five Celestial North Stars) of Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography (working title, unlocked). Dual upstream pins verified offline: Vol. I (61de48cd, DOI 10.5281/zenodo.24238086) and Vol. II (f014d4ef, DOI 10.5281/zenodo.25460784). Includes 5-fiber DuckDB pipeline (build/vol3.duckdb), 10 work_item slices (1 VERIFIED, 1 ACTIVE, 8 PLANNED), 13 core nodes (63 disjoint Lean 4 declarations across 3 Vol. III modules — UpperSetQuantale, RobustCutRankTouchstone, BoundarySharpness — plus support module HomotopyCRM.EmeraldInt, strictly Emerald [] axioms, 0 sorry, unused_structure_projections == []), 4 built-in WO-006 red-teaming gates (R1 Forgetful Differential, R2 mandatory _inhabited premise witnesses with AST anti-triviality GATE_R2_TRIVIAL_WITNESS, R3 Anti-Poisson-Bulging --strict-spec lock, R4 Cumulative Obligation Sieve), Hypergraph Matrix #1 (unseparated_pairs=0), deterministic Yoneda AI Capsule (llms.txt with Five Celestial North Stars, Croissant 1.0 JSON-LD, 13 skeletons, 63 declarations, touchstones, self-hosted badge, tarball), 3 Royal Octavo PDFs (0 overfull, 0 undefined refs, 0 BibTeX warnings), and standalone lean-export branch. External ATG preprints are benchmarked strictly under scientific neutrality."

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

echo "PUBLISH_VOL3_P0_HOST_OK repo=${GH_REPO} tag=${RELEASE_TAG} assets=${#ASSETS[@]}"

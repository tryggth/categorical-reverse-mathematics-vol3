#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -d "$REPO_ROOT/build/lean_toolchain/bin" ]; then
  export PATH="$REPO_ROOT/build/lean_toolchain/bin:$PATH"
fi

mkdir -p logs

GH_REPO="tryggth/categorical-reverse-mathematics-vol3"
RELEASE_TAG="v0.4.0-ch03"
EXPECTED_STATE="[STATE: Vol III | Phase 3 | Active slice: Chapter 3 Complete — Conservativity Ladder, Unsplit Cut Scars, Frame Torsors, & Beth/Diaconescu Split (v0.4.0-ch03) | Tainted nodes: 0]"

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
python3 scripts/gatekeeper.py --publish --strict-spec | tee logs/p3_gatekeeper_publish.log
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
  git commit -m "feat(ch03): open Part II / Chapter 3 (§§3.1-3.4) — conservativity ladder, unsplit cut scars, S_3 frame torsors, & Beth/Diaconescu split (v0.4.0-ch03)"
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
  git tag -a "$RELEASE_TAG" -m "Categorical Reverse Mathematics — Volume III: Part II / Chapter 3 Complete — Conservativity Ladder, Unsplit Cut Scars, Frame Torsors, & Beth/Diaconescu Split (v0.4.0-ch03)"
fi

echo "==> Step 4: Push main, gh-pages, lean-export, and annotated tag ${RELEASE_TAG}..."
git push origin main gh-pages lean-export "refs/tags/${RELEASE_TAG}"

echo "==> Step 5: Publish GitHub Release ${RELEASE_TAG} with 5 Royal Octavo PDFs and Yoneda AI Capsule tarball (6 assets)..."
ASSETS=(
  "build/tex/crm_vol3_monograph.pdf"
  "build/tex/crm_vol3_claims_ledger.pdf"
  "build/tex/course_pack_ch01_witness_quantales_and_atg.pdf"
  "build/tex/course_pack_ch02_overlap_cocycles_and_dialectica.pdf"
  "build/tex/course_pack_ch03_conservativity_and_choice_scars.pdf"
  "build/crm_vol3_yoneda_ai_capsule.tar.gz"
)
for f in "${ASSETS[@]}"; do
  if [ ! -f "$f" ]; then
    echo "ERROR: Missing release asset $f" >&2
    exit 1
  fi
done

RELEASE_TITLE="v0.4.0-ch03 — Categorical Reverse Mathematics — Volume III (Part II / Chapter 3 Complete)"
RELEASE_NOTES="Phase 3 release (v0.4.0-ch03) opening Part II and completing Chapter 3 (§§3.1–3.4) of Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography. Adds Hypergraph Matrix #4 (ch03_conservativity_and_choice_scars_grid; grids=4, unseparated_total=0) and 11 additive Chapter 3 nodes including 5 new Emerald Lean 4 formal nodes across 3 modules (SurjectionConnectedConservativity: 335 lines, SplitVsUnsplitCutScars: 420 lines, RelativeBethAndChoiceScars: 375 lines; all [] axioms, unused_structure_projections == []): pinned Vol. II anafunctor-vs-functorial Global Choice splitting contract, symbol registry, Part II / Chapter 3 roadmap, pointwise-equational PullbackSystem and four-rung conservativity ladder with 2-conservative scar annihilation, strict separation of connected arrow pullback (W_{-,1}), unsplit hyperconnected Z/4Z -> Z/2Z inflation (W_{-,2}), and forgetful Z/2Z torsor scar (W_+), split fixed-point scar effacement vs. unsplit exponential currying 1-cocycle scar, non-torsor S_3 base cover with principal Frame3 torsor trivialized over ordered pairs, relative Beth deck-automorphism obstruction on M_{0,2,2} and external point-cover choice vs. internal Diaconescu collapse on PSh(0 -> 1), 6-citation Cohort III literature grounding, Open Problem 3.1 (auto-synced to GitHub Issues), and Table 3.1 (Course Pack #3 root). Preserves 0 spec_hash drift across all 32 locked Phase 0–2 core nodes (0 basis_change_ledger.toml entries); 43/43 core nodes CLEAN, 20/20 audited formal nodes emerald ([] axioms, 249 disjoint Lean 4 declarations), 15/15 Cohort I AST Gate R2 witnesses PASS, 4 VERIFIED / 1 ACTIVE (Ch. 4) / 5 PLANNED work items, 7/7 pub_targets CLEAN, 5/5 Royal Octavo PDFs PASS (0 overfull, 0 BibTeX warnings, 0 undefined refs), 14/14 gh-pages URLs checked (0 dead), and deterministic Yoneda AI Capsule (43 skeletons)."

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

echo "PUBLISH_VOL3_CH03_HOST_OK repo=${GH_REPO} tag=${RELEASE_TAG} assets=${#ASSETS[@]}"

#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

if [ -d "$REPO_ROOT/build/lean_toolchain/bin" ]; then
  export PATH="$REPO_ROOT/build/lean_toolchain/bin:$PATH"
fi

mkdir -p logs

GH_REPO="tryggth/categorical-reverse-mathematics-vol3"
RELEASE_TAG="v0.5.0-ch04"
EXPECTED_STATE="[STATE: Vol III | Phase 4 | Active slice: Part II & Chapter 4 Complete — 4-Point Poset Circle, Lax Comma Nerves, Infinite Tower Escape, & Comonadic Kernels + Capsule Cue v2 (v0.5.0-ch04) | Tainted nodes: 0]"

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
python3 scripts/gatekeeper.py --publish --strict-spec | tee logs/p4_gatekeeper_publish.log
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
  git commit -m "feat(ch04): complete Part II / Chapter 4 (§§4.1-4.4) — poset circle, lax comma nerves, N^op escape, comonadic kernels, & OC-2 Capsule Cue v2 (v0.5.0-ch04)"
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
  git tag -a "$RELEASE_TAG" -m "Categorical Reverse Mathematics — Volume III: Part II & Chapter 4 Complete — 4-Point Poset Circle, Lax Comma Nerves, Infinite Tower Escape, & Comonadic Kernels + Capsule Cue v2 (v0.5.0-ch04)"
fi

echo "==> Step 4: Push main, gh-pages, lean-export, and annotated tag ${RELEASE_TAG}..."
git push origin main gh-pages lean-export "refs/tags/${RELEASE_TAG}"

echo "==> Step 5: Publish GitHub Release ${RELEASE_TAG} with 6 Royal Octavo PDFs and Yoneda AI Capsule tarball (7 assets)..."
ASSETS=(
  "build/tex/crm_vol3_monograph.pdf"
  "build/tex/crm_vol3_claims_ledger.pdf"
  "build/tex/course_pack_ch01_witness_quantales_and_atg.pdf"
  "build/tex/course_pack_ch02_overlap_cocycles_and_dialectica.pdf"
  "build/tex/course_pack_ch03_conservativity_and_choice_scars.pdf"
  "build/tex/course_pack_ch04_lax_comma_and_comonadic_scars.pdf"
  "build/crm_vol3_yoneda_ai_capsule.tar.gz"
)
for f in "${ASSETS[@]}"; do
  if [ ! -f "$f" ]; then
    echo "ERROR: Missing release asset $f" >&2
    exit 1
  fi
done

RELEASE_TITLE="v0.5.0-ch04 — Categorical Reverse Mathematics — Volume III (Part II & Chapter 4 Complete)"
RELEASE_NOTES="Phase 4 release (v0.5.0-ch04) enacting OC-2 geometric_cue Capsule Schema v2 (2.0-geometric-cue, zero hash drift) and completing Part II / Chapter 4 (§§4.1–4.4) of Categorical Reverse Mathematics — Volume III: Proof-Level Cohomology, Cut-Elimination Scars, and Quantitative Proof Tomography. Adds Hypergraph Matrix #5 (ch04_codescent_and_comonadic_kernels_grid; grids=5, unseparated_total=0, including NonEffectiveConservativeDescent separator) and 11 additive Chapter 4 nodes including 5 new Emerald Lean 4 formal nodes across 3 modules (PosetCircleSymmetricCollapse: 338 lines, DirectedLaxCommaDescent: 266 lines, UniversalComonadicKernel: 418 lines; all [] axioms, unused_structure_projections == []): pinned Vol. II Open Problem 9.4 contract, symbol registry, Chapter 4 roadmap, four-point poset circle sheaves and 4-stalk evaluation, symmetric point-pullback collapse and skyscraper bijective refutation vs. open 2-star Joyal-Tierney gluing control, general directed lax comma (p downarrow p) codescent equivalence with Mobius holonomy detection and countable (N^op, <=) infinite tower escape (OC-5), zero-axiom ScarGroup/AuxCover/InvariantCosetSection/CosetOrbitEq definitions, universal comonadic Giraud kernel bijection and OC-4 cross-part bridge joining Chapters 1-4, 5-citation Cohort III literature grounding, Open Problem 4.1 (auto-synced to GitHub Issues), and Table 4.1 (Course Pack #4 root). Preserves 0 spec_hash/body_hash/grounding_hash drift across all 43 locked Phase 0-3 core nodes (0 basis_change_ledger.toml entries); 54/54 core nodes CLEAN, 25/25 audited formal nodes emerald ([] axioms, 327 disjoint Lean 4 declarations), 18/18 Cohort I AST Gate R2 witnesses PASS, 5 VERIFIED (Parts I & II complete) / 1 ACTIVE (Part III / Ch. 5) / 4 PLANNED work items, 7/7 pub_targets CLEAN, 6/6 Royal Octavo PDFs PASS (0 overfull, 0 BibTeX warnings, 0 undefined refs), 15/15 gh-pages URLs checked (0 dead), and deterministic Yoneda AI Capsule v2 (54 skeletons, 50 verified 1-25 word geometric_cue fields, croissant.json updated)."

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

echo "PUBLISH_VOL3_CH04_HOST_OK repo=${GH_REPO} tag=${RELEASE_TAG} assets=${#ASSETS[@]}"

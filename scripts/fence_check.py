#!/usr/bin/env python3
"""Dual read-only upstream snapshot fence verification (`build/vol1_pin/` & `build/vol2_pin/`)."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import stat
import sys
import tomllib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "manifest.toml"
FENCE_LOG_PATH = REPO_ROOT / "logs" / "upstream_fence.log"
PIN_MANIFEST_NAME = ".pin_manifest.json"


def load_manifest() -> dict[str, Any]:
    return tomllib.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def resolve_pin_dir(vol: str, manifest: dict[str, Any] | None = None) -> tuple[str, Path]:
    cfg = manifest if manifest is not None else load_manifest()
    key = "vol1_pin_dir" if vol == "vol1" else "vol2_pin_dir"
    raw = str(cfg.get(key, f"build/{vol}_pin"))
    p = Path(raw)
    resolved = p.resolve() if p.is_absolute() else (REPO_ROOT / p).resolve()
    try:
        display = resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        display = raw
    return display, resolved


def collect_pin_digests(pin_dir: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(pin_dir, topdown=True, followlinks=False):
        for dname in dirnames:
            dp = Path(dirpath) / dname
            if dp.is_symlink():
                raise RuntimeError(f"Forbidden symlink inside pin directory: {dp}")
        for fname in filenames:
            fp = Path(dirpath) / fname
            if fp.is_symlink():
                raise RuntimeError(f"Forbidden symlink inside pin directory: {fp}")
            rel = fp.relative_to(pin_dir).as_posix()
            if rel == PIN_MANIFEST_NAME:
                continue
            digests[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    return dict(sorted(digests.items()))


def check_readonly_tree(pin_dir: Path) -> tuple[list[str], int]:
    writable: list[str] = []
    checked = 0

    def _inspect(path: Path) -> None:
        nonlocal checked
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode):
            writable.append(f"SYMLINK:{path.relative_to(pin_dir).as_posix()}")
            return
        checked += 1
        if (st.st_mode & 0o222) != 0:
            rel = "." if path == pin_dir else path.relative_to(pin_dir).as_posix()
            writable.append(f"{rel}(mode={oct(stat.S_IMODE(st.st_mode))})")

    _inspect(pin_dir)
    for dirpath, dirnames, filenames in os.walk(pin_dir, topdown=True, followlinks=False):
        for dname in dirnames:
            _inspect(Path(dirpath) / dname)
        for fname in filenames:
            _inspect(Path(dirpath) / fname)
    return writable, checked


def find_escaping_symlinks() -> list[str]:
    """Detect any symlink in repo (outside .git) escaping REPO_ROOT or pointing at upstream Vol I/II."""
    hits: list[str] = []
    repo_resolved = REPO_ROOT.resolve()
    forbidden_names = {"categorical-reverse-mathematics", "categorical-reverse-mathematics-vol2"}
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT, topdown=True, followlinks=False):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in [*dirnames, *filenames]:
            p = Path(dirpath) / name
            if not p.is_symlink():
                continue
            raw_target = os.readlink(p)
            target_path = Path(raw_target)
            resolved = target_path.resolve() if target_path.is_absolute() else (p.parent / target_path).resolve()
            escapes_repo = resolved != repo_resolved and repo_resolved not in resolved.parents
            hits_upstream = any(fn in target_path.parts for fn in forbidden_names)
            if escapes_repo or hits_upstream:
                hits.append(f"{p.relative_to(REPO_ROOT).as_posix()} -> {raw_target}")
    return sorted(hits)


def verify_single_pin(vol: str, manifest: dict[str, Any]) -> tuple[bool, str, list[str]]:
    expected_head = str(manifest[f"{vol}_pinned_head"]).strip()
    pin_rel, pin_dir = resolve_pin_dir(vol, manifest)
    pin_manifest_path = pin_dir / PIN_MANIFEST_NAME
    diffs: list[str] = []
    if not pin_manifest_path.is_file():
        return False, f"{vol}:missing({pin_rel}/{PIN_MANIFEST_NAME})", [f"{vol}:MISSING_PIN_MANIFEST"]
    try:
        pin_data = json.loads(pin_manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"{vol}:invalid_manifest", [f"{vol}:INVALID_PIN_MANIFEST:{exc}"]

    pinned_commit = str(pin_data.get("pinned_commit", ""))
    recorded_head = str(pin_data.get("pinned_head", ""))
    if recorded_head != expected_head:
        diffs.append(f"{vol}:PINNED_HEAD_MISMATCH expected={expected_head} actual={recorded_head}")
    if not pinned_commit.startswith(expected_head):
        diffs.append(f"{vol}:COMMIT_PREFIX_MISMATCH expected_prefix={expected_head} actual={pinned_commit}")

    expected_files = pin_data.get("files", {})
    if not isinstance(expected_files, dict) or not expected_files:
        diffs.append(f"{vol}:EMPTY_OR_INVALID_PIN_FILES")
    else:
        try:
            actual_files = collect_pin_digests(pin_dir)
        except Exception as exc:
            diffs.append(f"{vol}:PIN_WALK_ERROR:{exc}")
            actual_files = {}
        if actual_files != expected_files:
            exp_keys, act_keys = set(expected_files), set(actual_files)
            missing = sorted(exp_keys - act_keys)
            extra = sorted(act_keys - exp_keys)
            changed = sorted(k for k in (exp_keys & act_keys) if expected_files[k] != actual_files[k])
            diffs.append(
                f"{vol}:DIGEST_MISMATCH missing={missing[:5]} extra={extra[:5]} changed={changed[:5]}"
            )

    writable_entries, readonly_checked = check_readonly_tree(pin_dir)
    if writable_entries:
        diffs.append(f"{vol}:WRITABLE_OR_SYMLINK_IN_PIN entries={writable_entries[:5]}")

    summary = (
        f"{vol}={pin_rel}@{expected_head}({pinned_commit[:12]}) "
        f"files={len(expected_files) if isinstance(expected_files, dict) else 0} "
        f"readonly_checked={readonly_checked}"
    )
    return len(diffs) == 0, summary, diffs


def cmd_verify() -> int:
    FENCE_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    checked_at = dt.datetime.now(dt.timezone.utc).isoformat()
    manifest = load_manifest()

    if os.environ.get("GITHUB_ACTIONS") == "true":
        _, p1 = resolve_pin_dir("vol1", manifest)
        _, p2 = resolve_pin_dir("vol2", manifest)
        if not (p1 / PIN_MANIFEST_NAME).exists() and not (p2 / PIN_MANIFEST_NAME).exists():
            log_text = f"[{checked_at}] SKIPPED_REMOTE_CI dual_pins_absent\n"
            FENCE_LOG_PATH.write_text(log_text, encoding="utf-8")
            sys.stdout.write(log_text)
            return 0

    all_diffs: list[str] = []
    summaries: list[str] = []
    for vol in ("vol1", "vol2"):
        _, summ, diffs = verify_single_pin(vol, manifest)
        summaries.append(summ)
        all_diffs.extend(diffs)

    bad_symlinks = find_escaping_symlinks()
    if bad_symlinks:
        all_diffs.append(f"ESCAPING_OR_UPSTREAM_SYMLINKS links={bad_symlinks[:5]}")

    if all_diffs:
        log_text = f"[{checked_at}] FENCE_VERIFY_FAIL {' ; '.join(summaries)}\n" + "\n".join(all_diffs) + "\n"
        FENCE_LOG_PATH.write_text(log_text, encoding="utf-8")
        sys.stderr.write(log_text)
        return 1

    log_text = f"[{checked_at}] FENCE_VERIFY_OK {' ; '.join(summaries)} escaping_symlinks=0\n"
    FENCE_LOG_PATH.write_text(log_text, encoding="utf-8")
    sys.stdout.write(log_text)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Volume III dual upstream immutable pin & fence checker.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--verify", action="store_true", help="Verify build/vol1_pin and build/vol2_pin offline.")
    args = parser.parse_args()
    if args.verify:
        return cmd_verify()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

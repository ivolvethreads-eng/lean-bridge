"""Build-stamped index of formally checked registry theorems.

A successful `lake build` kernel-checks the theorem declarations in
PRJ199.Research.lean. This module lets requests resolve to those already
compiled declarations without starting a fresh Lean process for every claim.
It deliberately refuses to return VERIFIED when the stamp is absent or stale.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
STAMP_PATH = ROOT / ".prj199_build_stamp.json"
RESEARCH_OLEAN = ROOT / ".lake" / "build" / "lib" / "lean" / "PRJ199" / "Research.olean"

# These theorem declarations are in PRJ199/Research.lean and are included in
# the successful `lake build` target. Each is an already-compiled Lean proof.
PRECOMPILED_THEOREMS: dict[str, str] = {
    "sat_np_complete": "PRJ199.Research.sat_is_np_complete",
    "three_sat_np_complete": "PRJ199.Research.three_sat_is_np_complete",
    "p_subset_np": "PRJ199.Research.p_subset_np_claim",
    "cnfsat_to_3sat": "PRJ199.Research.cnfsat_to_three_sat",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def input_files() -> list[Path]:
    paths = [
        ROOT / "lean-toolchain",
        ROOT / "lakefile.toml",
        ROOT / "lake-manifest.json",
        ROOT / "PRJ199.lean",
        ROOT / "claim_registry.json",
        ROOT / "claim_engine.py",
        ROOT / "precompiled_proofs.py",
        ROOT / "bridge_server.py",
    ]
    paths.extend((ROOT / "PRJ199").rglob("*.lean"))
    # Deduplicate, ignore missing files here so we can emit one clean
    # diagnostic from inspect_build_state / the prepare script.
    return sorted({p for p in paths if p.is_file()})


def source_fingerprint() -> str:
    digest = hashlib.sha256()
    for path in input_files():
        rel = path.relative_to(ROOT).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def required_inputs() -> list[str]:
    required = [ROOT / "lean-toolchain", ROOT / "lakefile.toml", ROOT / "lake-manifest.json", ROOT / "PRJ199.lean", ROOT / "claim_registry.json", ROOT / "claim_engine.py", ROOT / "precompiled_proofs.py", ROOT / "bridge_server.py"]
    return [p.relative_to(ROOT).as_posix() for p in required if not p.is_file()]


def write_build_stamp() -> dict[str, Any]:
    missing = required_inputs()
    if missing:
        raise FileNotFoundError("Missing required build input(s): " + ", ".join(missing))
    if not RESEARCH_OLEAN.is_file():
        raise FileNotFoundError(
            f"Compiled theorem module not found: {RESEARCH_OLEAN}. Run `lake build` successfully first."
        )
    data = {
        "schema_version": 1,
        "verification_mode": "precompiled_registry",
        "toolchain": (ROOT / "lean-toolchain").read_text(encoding="utf-8").strip(),
        "source_fingerprint": source_fingerprint(),
        "research_olean_sha256": _sha256(RESEARCH_OLEAN),
        "module": "PRJ199.Research",
        "theorems": PRECOMPILED_THEOREMS,
        "statement": "A successful `lake build` kernel-checks these registered theorem declarations; runtime requests resolve claims to these precompiled declarations without re-running Lean.",
    }
    STAMP_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def inspect_build_state() -> tuple[bool, str, dict[str, Any] | None]:
    """Return whether the build stamp matches the current sources/artifact."""
    if not STAMP_PATH.is_file():
        return False, "No build stamp found. Run `python scripts/prepare_runtime.py` before starting the bridge.", None
    if not RESEARCH_OLEAN.is_file():
        return False, "Compiled PRJ199.Research.olean is missing. Run `lake build` successfully.", None
    missing = required_inputs()
    if missing:
        return False, "Missing build input(s): " + ", ".join(missing), None
    try:
        stamp = json.loads(STAMP_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return False, f"Could not read build stamp: {exc}", None
    if stamp.get("schema_version") != 1:
        return False, "Unsupported build stamp schema; rerun `python scripts/prepare_runtime.py`.", stamp
    if stamp.get("source_fingerprint") != source_fingerprint():
        return False, "Build stamp is stale because a Lean source, registry, or project manifest changed; rerun `python scripts/prepare_runtime.py`.", stamp
    try:
        olean_hash = _sha256(RESEARCH_OLEAN)
    except OSError as exc:
        return False, f"Could not read compiled theorem module: {exc}", stamp
    if stamp.get("research_olean_sha256") != olean_hash:
        return False, "Compiled theorem artifact differs from the recorded build; rerun `python scripts/prepare_runtime.py`.", stamp
    return True, "Build stamp matches the current sources and compiled PRJ199.Research module.", stamp

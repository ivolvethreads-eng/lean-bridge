from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from openai import OpenAI

from claim_engine import REGISTRY, build_theorem, classify
from precompiled_proofs import PRECOMPILED_THEOREMS, inspect_build_state

ROOT = Path(__file__).resolve().parent
MODEL = os.getenv("PRJ199_MODEL", "Phi-3-mini-4k-instruct-q4.gguf")
LLM_BASE_URL = os.getenv("PRJ199_LLM_BASE_URL", "http://127.0.0.1:1337/v1")
MAX_RETRIES = int(os.getenv("PRJ199_MAX_RETRIES", "3"))
# Initial Lean imports can be slower on Windows-mounted WSL paths. Keep this
# configurable and separate tool timeouts from mathematical rejection.
LEAN_TIMEOUT = int(os.getenv("PRJ199_LEAN_TIMEOUT", "90"))
ENABLE_DEMO = os.getenv("PRJ199_ENABLE_DEMO", "0") == "1"
ENABLE_LLM_FALLBACK = os.getenv("PRJ199_ENABLE_LLM_FALLBACK", "0") == "1"
# Default to resolving claims against theorem declarations already checked by
# `lake build`. Set PRJ199_VERIFICATION_MODE=dynamic to benchmark per-request Lean.
VERIFICATION_MODE = os.getenv("PRJ199_VERIFICATION_MODE", "precompiled_registry").strip().lower()
PRECOMPILED_BUILD_READY, PRECOMPILED_BUILD_DIAGNOSTIC, PRECOMPILED_BUILD_STAMP = inspect_build_state()

app = FastAPI(title="PRJ_199 Lean Complexity Verifier", version="0.3.0")
llm = OpenAI(base_url=LLM_BASE_URL, api_key="not-needed")

FORM_SYS = """You are the PRJ_199 claim interpretation component.
Return JSON only.
Schema:
{
  \"claim_key\": \"sat_np_complete|three_sat_np_complete|p_subset_np|cnfsat_to_3sat|unknown\",
  \"confidence\": 0.0
}
Do not output Lean code.
Do not invent theorem names.
"""


def ask(prompt: str, system: str | None = None, temp: float = 0.0) -> str:
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = llm.chat.completions.create(
        model=MODEL,
        messages=messages,
        temperature=temp,
        timeout=90,
    )
    return response.choices[0].message.content or ""


def _wsl_path(path: Path, wsl_exe: str) -> str:
    result = subprocess.run([wsl_exe, "wslpath", "-a", str(path)], capture_output=True, text=True, timeout=10)
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout or "wslpath failed").strip())
    return result.stdout.strip()


def _run_lake(cmd: list[str], *, timeout: int, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    """Run Lake natively on Unix/WSL, or through WSL when Python runs on Windows."""
    if os.name != "nt":
        # The caller marks path arguments as __PATH__:... so Windows can map
        # them with wslpath. On native Linux/WSL, strip that marker too; passing
        # it literally makes Lean try to open a non-existent filename.
        native_cmd = [
            item.removeprefix("__PATH__:") if item.startswith("__PATH__:") else item
            for item in cmd
        ]
        return subprocess.run(native_cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)

    wsl_exe = os.getenv("PRJ199_WSL", r"C:\Windows\System32\wsl.exe")
    wsl_cwd = _wsl_path(cwd, wsl_exe)
    converted = []
    for item in cmd:
        if item.startswith("__PATH__:"):
            converted.append(_wsl_path(Path(item.removeprefix("__PATH__:")), wsl_exe))
        else:
            converted.append(item)
    import shlex
    shell = f"cd {shlex.quote(wsl_cwd)} && " + " ".join(shlex.quote(part) for part in converted)
    return subprocess.run([wsl_exe, "bash", "-lc", shell], capture_output=True, text=True, timeout=timeout)


def _run_lean_uncached(code: str, timeout: int = LEAN_TIMEOUT) -> tuple[str, str]:
    """Check one candidate theorem using cached project imports.

    Returns VERIFIED, UNVERIFIED, or ERROR. Project dependencies should be
    built once with `lake build`; the generated check imports the compiled
    adapter rather than recompiling its source on every request.
    """
    adapter = ROOT / "PRJ199" / "Research.lean"
    if not adapter.exists():
        return "ERROR", f"Missing research adapter: {adapter}"

    with tempfile.NamedTemporaryFile(
        "w", suffix=".lean", delete=False, encoding="utf-8", dir=ROOT
    ) as tmp:
        tmp.write("import PRJ199.Research\nopen _root_.Complexity\n\nnamespace PRJ199RuntimeCheck\n" + code + "\nend PRJ199RuntimeCheck\n")
        tmp_path = Path(tmp.name)

    try:
        result = _run_lake(["lake", "env", "lean", "__PATH__:" + str(tmp_path)], timeout=timeout)
        diag = (result.stderr or result.stdout or "").strip()
        if result.returncode == 0:
            return "VERIFIED", diag
        lowered = diag.lower()
        if any(marker in lowered for marker in ["unknown module prefix", "unknown package", "file not found", "no such file", "lake: command not found", "not recognized as an internal", "wsl.exe", "timed out"]):
            return "ERROR", diag or "Lean/Lake toolchain unavailable or project dependencies not built."
        return "UNVERIFIED", diag or "Lean rejected the generated theorem candidate."
    except subprocess.TimeoutExpired:
        return "ERROR", f"Lean check timed out after {timeout}s."
    except Exception as exc:
        return "ERROR", f"Could not execute Lean/Lake: {exc}"
    finally:
        tmp_path.unlink(missing_ok=True)


# Cache only mathematical outcomes. Toolchain/build errors are not cached so
# that a repaired environment can be retried without restarting the process.
_LEAN_RESULT_CACHE: dict[tuple[str, int], tuple[str, str]] = {}


def run_lean(code: str, timeout: int = LEAN_TIMEOUT) -> tuple[str, str]:
    cache_key = (code, timeout)
    cached = _LEAN_RESULT_CACHE.get(cache_key)
    if cached is not None:
        return cached
    result = _run_lean_uncached(code, timeout)
    if result[0] in {"VERIFIED", "UNVERIFIED"}:
        _LEAN_RESULT_CACHE[cache_key] = result
    return result


def _verify_registered_candidate(key: str, theorem: str, timeout: int = LEAN_TIMEOUT) -> tuple[str, str, str]:
    """Return status, diagnostic, and verification mode for one registry key."""
    if VERIFICATION_MODE == "precompiled_registry":
        reference = PRECOMPILED_THEOREMS.get(key)
        if not reference:
            return "ERROR", f"No precompiled theorem reference is registered for key {key!r}.", "precompiled_registry"
        if not PRECOMPILED_BUILD_READY:
            return "ERROR", PRECOMPILED_BUILD_DIAGNOSTIC, "precompiled_registry"
        return (
            "VERIFIED",
            f"Precompiled theorem reference: {reference}. The corresponding declaration was kernel-checked during the successful `lake build` recorded in .prj199_build_stamp.json. This request performed registry resolution; it did not launch a Lean subprocess.",
            "precompiled_registry",
        )
    if VERIFICATION_MODE == "dynamic":
        status, diagnostic = run_lean(theorem, timeout)
        return status, diagnostic, "dynamic_lean"
    return "ERROR", f"Unsupported PRJ199_VERIFICATION_MODE={VERIFICATION_MODE!r}; use precompiled_registry or dynamic.", VERIFICATION_MODE


def deterministic_resolution(claim: str) -> dict[str, Any]:
    key, spec = classify(claim)
    if key in {"general", "unsupported_claim", "unsafe_claim", "unsupported_complexity_domain"}:
        return {"status": "UNSUPPORTED", "claim_key": key, "attempts": 0,
                "lean_code": "", "diagnostics": spec.get("reason", "No formal theorem registered."),
                "verification_mode": "router_only"}

    theorem = build_theorem(key, spec)
    status, diag, mode = _verify_registered_candidate(key, theorem)
    reference = PRECOMPILED_THEOREMS.get(key, "")
    displayed_formal = theorem
    if mode == "precompiled_registry" and reference:
        displayed_formal = f"-- Precompiled Lean declaration: {reference}\n-- Kernel-checked during lake build; no Lean subprocess ran for this request."
    return {
        "status": status,
        "claim_key": key,
        "attempts": 1,
        "lean_code": displayed_formal,
        "theorem_reference": reference,
        "diagnostics": diag,
        "verification_mode": mode,
    }



def result_payload(result: dict[str, Any]) -> dict[str, Any]:
    """Stable machine-readable contract for GUI/benchmark clients."""
    return {
        "status": result["status"],
        "claim_key": result["claim_key"],
        "attempts": result["attempts"],
        "lean_code": result["lean_code"],
        "diagnostics": result["diagnostics"],
        "verification_mode": result.get("verification_mode", VERIFICATION_MODE),
        "theorem_reference": result.get("theorem_reference", ""),
    }


def llm_guided_resolution(claim: str) -> dict[str, Any]:
    last = ""
    saw_formal_candidate = False
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            raw = ask("Classify this claim:\n" + claim, FORM_SYS, 0.0)
        except Exception as exc:
            return {"status": "ERROR", "claim_key": "unknown", "attempts": attempt,
                    "lean_code": "", "diagnostics": f"LLM service error: {exc}"}
        try:
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            payload = json.loads(match.group(0)) if match else {}
            key = str(payload.get("claim_key", "unknown"))
        except (json.JSONDecodeError, TypeError, AttributeError) as exc:
            last = f"Could not parse LLM classification: {exc}"
            continue
        if key not in REGISTRY:
            last = "LLM returned no supported registry key."
            continue
        theorem = build_theorem(key, REGISTRY[key])
        saw_formal_candidate = True
        status, diag, mode = _verify_registered_candidate(key, theorem)
        if status == "VERIFIED":
            return {"status": "VERIFIED", "claim_key": key, "attempts": attempt,
                    "lean_code": theorem, "diagnostics": diag,
                    "theorem_reference": PRECOMPILED_THEOREMS.get(key, ""),
                    "verification_mode": mode}
        if status == "ERROR":
            return {"status": "ERROR", "claim_key": key, "attempts": attempt,
                    "lean_code": theorem, "diagnostics": diag,
                    "theorem_reference": PRECOMPILED_THEOREMS.get(key, ""),
                    "verification_mode": mode}
        last = diag
    final_status = "UNVERIFIED" if saw_formal_candidate else "UNSUPPORTED"
    return {"status": final_status, "claim_key": "unknown", "attempts": MAX_RETRIES,
            "lean_code": "", "diagnostics": last or "No supported theorem candidate was produced."}


@app.get("/v1/models")
def models() -> dict[str, Any]:
    return {"object": "list", "data": [{"id": "lean-verifier", "object": "model", "created": 1, "owned_by": "local"}]}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "prj199-lean-verifier"}


@app.post("/v1/verify")
def verify(body: dict[str, Any]):
    claim = str(body.get("claim", "")).strip()
    if not claim:
        return {"status": "ERROR", "diagnostics": "Missing 'claim'."}

    result = deterministic_resolution(claim)
    if ENABLE_LLM_FALLBACK and result["status"] == "UNSUPPORTED" and result.get("claim_key") not in {"unsafe_claim"} and "complexity" in claim.lower():
        result = llm_guided_resolution(claim)
    return result_payload(result)


@app.post("/v1/chat/completions")
def chat(body: dict[str, Any]):
    messages = body.get("messages", [])
    query = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")

    # Phase-2 default: deterministic registry -> real Complexitylib theorem -> Lean kernel.
    result = deterministic_resolution(query)

    if ENABLE_LLM_FALLBACK and result["status"] == "UNSUPPORTED" and result.get("claim_key") not in {"unsafe_claim"} and "complexity" in query.lower():
        # Let the LLM help map natural language to a supported formal claim,
        # but it still cannot invent the theorem that reaches Lean.
        result = llm_guided_resolution(query)

    report = (
        f"STATUS: {result['status']}\n"
        f"CLAIM_KEY: {result['claim_key']}\n"
        f"ATTEMPTS: {result['attempts']}\n\n"
        f"FORMAL LEAN:\n{result['lean_code']}\n\n"
        f"DIAGNOSTICS:\n{result['diagnostics']}"
    )
    structured = bool(body.get("x_prj199_structured")) or (
        isinstance(body.get("response_format"), dict)
        and body["response_format"].get("type") == "json_object"
    )
    content = json.dumps(result_payload(result), ensure_ascii=False) if structured else report

    request_id = "chatcmpl-" + uuid.uuid4().hex[:8]
    created = int(time.time())

    if not body.get("stream", False):
        return {
            "id": request_id,
            "object": "chat.completion",
            "created": created,
            "model": "lean-verifier",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        }

    def generate():
        for i in range(0, len(content), 40):
            yield "data: " + json.dumps({
                "id": request_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": "lean-verifier",
                "choices": [{"index": 0, "delta": {"content": content[i:i+40]}, "finish_reason": None}],
            }) + "\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")

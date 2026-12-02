"""MCP adapter exposing the existing PRJ199 /v1/verify API to Jan Desktop.

Run this over STDIO from Jan's MCP configuration. Keep stdout reserved for MCP;
all diagnostics go to stderr through Python's logging module.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

VERIFY_URL = os.getenv(
    "LEAN_VERIFY_URL", "http://127.0.0.1:8000/v1/verify"
).strip()
VERIFY_FIELD = os.getenv("LEAN_VERIFY_FIELD", "claim").strip() or "claim"
HTTP_TIMEOUT = float(os.getenv("LEAN_VERIFY_TIMEOUT", "20"))

logging.basicConfig(level=os.getenv("JAN_LEAN_MCP_LOG_LEVEL", "WARNING"), stream=__import__("sys").stderr)
log = logging.getLogger("jan-lean-mcp")

mcp = FastMCP(
    "PRJ199 Lean Complexity Verifier",
    instructions=(
        "Use verify_complexity_claim when a user asks whether a computational-"
        "complexity claim inside a natural-language story is formally supported. "
        "Extract one precise proposition and submit that proposition verbatim as "
        "candidate_claim. The tool forwards it to the local PRJ199 verifier and "
        "returns the API's result; do not invent a verdict if the tool fails."
    ),
)


def _pretty(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, indent=2)
    except (TypeError, ValueError):
        return str(value)


@mcp.tool()
async def verify_complexity_claim(story: str, candidate_claim: str) -> str:
    """Ask the PRJ199 verifier about a complexity claim extracted from a story.

    Args:
        story: The user's original real-life story or question, for context.
        candidate_claim: One concise proposition extracted from the story, for
            example "SAT is NP-complete" or "polynomial-time many-one
            reductions are transitive". Do not put the explanation here.

    Returns the verifier's raw structured result plus the submitted claim.
    """
    story = (story or "").strip()
    claim = (candidate_claim or "").strip()
    if not claim:
        return _pretty({
            "tool_error": "candidate_claim must not be empty",
            "instruction": "Extract one precise proposition, then call this tool again.",
        })
    if len(claim) > 2000:
        return _pretty({"tool_error": "candidate_claim is too long (limit 2000 characters)"})

    payload = {VERIFY_FIELD: claim}
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            response = await client.post(VERIFY_URL, json=payload)
    except httpx.ConnectError:
        return _pretty({
            "tool_error": "Cannot connect to the PRJ199 verifier API.",
            "endpoint": VERIFY_URL,
            "next_step": "Start bridge_server.py on 127.0.0.1:8000, then retry.",
        })
    except httpx.TimeoutException:
        return _pretty({
            "tool_error": "The PRJ199 verifier API timed out.",
            "endpoint": VERIFY_URL,
            "timeout_seconds": HTTP_TIMEOUT,
        })
    except httpx.HTTPError as exc:
        log.exception("HTTP error calling verifier")
        return _pretty({"tool_error": f"HTTP client error: {type(exc).__name__}: {exc}"})

    try:
        result: Any = response.json()
    except ValueError:
        result = {"raw_response": response.text[:6000]}

    wrapped = {
        "submitted_claim": claim,
        "source_story": story,
        "verifier_endpoint": VERIFY_URL,
        "http_status": response.status_code,
        "verifier_result": result,
    }
    if not response.is_success:
        wrapped["tool_error"] = "Verifier returned a non-success HTTP status; do not treat this as a mathematical verdict."
        wrapped["configuration_hint"] = (
            f"This adapter sends JSON field {VERIFY_FIELD!r}. If the endpoint returns HTTP 422, "
            "check the VerifyRequest model in bridge_server.py and set LEAN_VERIFY_FIELD to its actual field name."
        )
    return _pretty(wrapped)


if __name__ == "__main__":
    # MCP uses stdin/stdout for its protocol. Do not print banners to stdout.
    mcp.run(transport="stdio")

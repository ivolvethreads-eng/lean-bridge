
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REGISTRY = json.loads(
    (ROOT / "claim_registry.json").read_text(encoding="utf-8")
)

_NEGATION = re.compile(
    r"\b(?:not|isn't|isnt|aren't|arent|never|false|incorrect|cannot|can't|cant|"
    r"doesn't|doesnt|does not|no longer|not true|not known)\b",
    re.IGNORECASE,
)

_COMPOUND = re.compile(
    r"(?:;|\bbut\b|\bhowever\b|\bwhereas\b|\balthough\b|\byet\b)",
    re.IGNORECASE,
)


def normalize(text: str) -> str:
    text = (
        text.lower()
        .strip()
        .replace("three-sat", "3sat")
        .replace("3-sat", "3sat")
    )
    text = re.sub(r"[^a-z0-9_≤ₚ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _canonical_question(text: str) -> str:
    n = normalize(text)

    n = re.sub(
        r"^(?:please\s+)?"
        r"(?:it is true that|is it true that|"
        r"tell me whether|can you confirm whether)\s+",
        "",
        n,
    )
    n = re.sub(
        r"^the known statement that (.+) holds$",
        r"\1",
        n,
    )
    n = re.sub(
        r"^the theorem says\s+",
        "",
        n,
    )

    patterns = [
        (r"^is (sat|3sat) np complete$", r"\1 is np complete"),
        (r"^is (sat|3sat) np complete or not$", r"\1 is np complete"),
        (
            r"^does every problem in p belong to np$",
            "every problem in p is also in np",
        ),
        (r"^is p a subset of np$", "p is a subset of np"),
        (r"^does cnf sat reduce to 3sat$", "cnf sat reduces to 3sat"),
        (
            r"^does cnf sat reduce to three sat$",
            "cnfsat reduces to threesat",
        ),
    ]

    for pattern, replacement in patterns:
        if re.fullmatch(pattern, n):
            n = re.sub(pattern, replacement, n)
            break

    return n


def classify(claim: str) -> tuple[str, dict[str, Any]]:
    if not claim or not claim.strip():
        return "unsupported_claim", {"reason": "Empty claim."}

    if _NEGATION.search(claim):
        return "unsafe_claim", {
            "reason": (
                "Negated wording is outside the positive-claim registry; "
                "no theorem was attempted."
            )
        }

    if _COMPOUND.search(claim):
        return "unsafe_claim", {
            "reason": (
                "Compound claims must be split into atomic claims; "
                "no theorem was attempted."
            )
        }

    n = _canonical_question(claim)

    candidates: list[tuple[int, str, dict[str, Any]]] = []

    for key, spec in REGISTRY.items():
        for phrase in spec["phrases"]:
            p = normalize(phrase)

            # Exact equality prevents a theorem phrase embedded in
            # a longer, unrelated claim from being accepted.
            if n == p:
                candidates.append((len(p), key, spec))

    if candidates:
        _, key, spec = max(candidates, key=lambda item: item[0])
        return key, spec

    if "vertex cover" in n or "vertexcover" in n:
        return "unsupported_complexity_domain", {
            "reason": (
                "Vertex Cover is not exposed by the current formal registry."
            )
        }

    if any(
        token in n
        for token in [
            "complexity",
            "np complete",
            "polynomial",
            "reduc",
            "lean",
            "sat",
            "subset of np",
        ]
    ):
        return "unsupported_claim", {
            "reason": (
                "No registered theorem unambiguously matches this claim."
            )
        }

    return "general", {
        "reason": (
            "This is outside the supported computational-complexity claim set."
        )
    }


def build_theorem(key: str, spec: dict[str, Any]) -> str:
    if key not in REGISTRY:
        raise KeyError(key)

    return spec["lean"]

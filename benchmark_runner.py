from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from claim_engine import REGISTRY, classify, normalize


def call_verify(url: str, claim: str) -> dict[str, Any]:
    payload = {"claim": claim}
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        raw = json.loads(response.read().decode("utf-8"))
    return raw if isinstance(raw, dict) else {"status": "ERROR", "diagnostics": "Non-object response"}


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, round((len(ordered) - 1) * q)))
    return ordered[idx]



def candidate_status(key: str) -> str:
    return "VERIFIED" if key in REGISTRY else "UNSUPPORTED"


def baseline_substring_key(claim: str) -> str:
    """Transparent weak baseline: longest registry phrase as a raw substring."""
    text = normalize(claim)
    matches: list[tuple[int, str]] = []
    for key, spec in REGISTRY.items():
        for phrase in spec["phrases"]:
            normalized_phrase = normalize(phrase)
            if normalized_phrase and normalized_phrase in text:
                matches.append((len(normalized_phrase), key))
    return max(matches)[1] if matches else "unsupported"


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the PRJ199 labelled claim benchmark against /v1/verify.")
    ap.add_argument("--url", default="http://127.0.0.1:8000/v1/verify")
    ap.add_argument("--input", default="benchmarks/claims.json")
    ap.add_argument("--output", default="benchmarks/results.json")
    ap.add_argument("--repeat", type=int, default=1, help="Repeat each item; repeated runs may hit the theorem cache.")
    args = ap.parse_args()
    if args.repeat < 1:
        ap.error("--repeat must be >= 1")

    claims = json.loads(Path(args.input).read_text(encoding="utf-8"))
    # Labelled classifier-only comparisons are recorded separately from live
    # Lean/API results, so tool failures cannot masquerade as math errors.
    classifier_rows = []
    for item in claims:
        conservative_key, _ = classify(item["claim"])
        baseline_key = baseline_substring_key(item["claim"])
        conservative_status = candidate_status(conservative_key)
        baseline_status = candidate_status(baseline_key)
        classifier_rows.append({
            "id": item["id"], "expected_status": item["expected_status"],
            "conservative_key": conservative_key, "conservative_status": conservative_status,
            "baseline_key": baseline_key, "baseline_status": baseline_status,
        })

    results: list[dict[str, Any]] = []
    for item in claims:
        for rep in range(args.repeat):
            started = time.perf_counter()
            try:
                response = call_verify(args.url, item["claim"])
                latency = time.perf_counter() - started
                row = {
                    "id": item["id"], "category": item.get("category", "unspecified"),
                    "claim": item["claim"], "expected_status": item["expected_status"],
                    "status": response.get("status", "ERROR"),
                    "claim_key": response.get("claim_key", ""),
                    "attempts": response.get("attempts", 0),
                    "latency_seconds": round(latency, 4),
                    "diagnostics": response.get("diagnostics", ""),
                    "verification_mode": response.get("verification_mode", "unknown"),
                    "theorem_reference": response.get("theorem_reference", ""),
                    "repeat_index": rep + 1,
                }
            except (Exception, urllib.error.URLError) as exc:
                row = {
                    "id": item["id"], "category": item.get("category", "unspecified"),
                    "claim": item["claim"], "expected_status": item["expected_status"],
                    "status": "ERROR", "error": str(exc),
                    "latency_seconds": round(time.perf_counter() - started, 4),
                    "repeat_index": rep + 1,
                }
            results.append(row)
            print(f"{row['id']} rep={rep + 1} expected={row['expected_status']} got={row['status']} latency={row['latency_seconds']:.4f}s")
            if row['status'] == "ERROR":
                detail = row.get("diagnostics") or row.get("error") or "No diagnostic returned"
                print(f"  ERROR DETAIL: {str(detail)[:500]}")

    comparable = [r for r in results if r.get("status") != "ERROR"]
    verified_expected_negative = [r for r in results if r["expected_status"] != "VERIFIED"]
    latencies = [float(r["latency_seconds"]) for r in results]
    modes: dict[str, int] = {}
    for row in results:
        mode = str(row.get("verification_mode", "unknown"))
        modes[mode] = modes.get(mode, 0) + 1
    only_precompiled = bool(results) and set(modes).issubset({"precompiled_registry", "router_only"})
    nonverified_labels = [r for r in classifier_rows if r["expected_status"] != "VERIFIED"]
    summary = {
        "dataset_path": args.input,
        "items_in_dataset": len(claims),
        "classifier_only": {
            "baseline_substring_status_agreement": sum(r["baseline_status"] == r["expected_status"] for r in classifier_rows) / len(classifier_rows) if classifier_rows else None,
            "conservative_matcher_status_agreement": sum(r["conservative_status"] == r["expected_status"] for r in classifier_rows) / len(classifier_rows) if classifier_rows else None,
            "baseline_false_verified_candidates_on_nonverified_labels": sum(r["baseline_status"] == "VERIFIED" for r in nonverified_labels),
            "conservative_false_verified_candidates_on_nonverified_labels": sum(r["conservative_status"] == "VERIFIED" for r in nonverified_labels),
            "note": "Classifier-only results are not Lean proof results; labels are a manually curated, scope-limited challenge set, not an independent benchmark corpus.",
        },
        "classifier_rows": classifier_rows,
        "runs": len(results),
        "verification_modes": modes,
        "non_error_verdicts": len(comparable),
        "tool_errors": len(results) - len(comparable),
        "status_agreement_among_non_error_verdicts": (sum(r["status"] == r["expected_status"] for r in comparable) / len(comparable)) if comparable else None,
        "overall_exact_status_agreement_including_errors": (sum(r["status"] == r["expected_status"] for r in results) / len(results)) if results else None,
        "false_positive_verified_count_on_expected_nonverified": sum(r.get("status") == "VERIFIED" for r in verified_expected_negative),
        "false_verification_rate_on_expected_nonverified": (sum(r.get("status") == "VERIFIED" for r in verified_expected_negative) / len(verified_expected_negative)) if verified_expected_negative else None,
        "median_latency_seconds": statistics.median(latencies) if latencies else None,
        "p95_latency_seconds": percentile(latencies, 0.95),
        "runtime_lean_subprocess_checks": 0 if only_precompiled else "not inferred from API results",
        "latency_interpretation": "In precompiled_registry mode, latency measures claim routing and lookup of a theorem declaration checked during lake build; it excludes Lean kernel checking at request time." if only_precompiled else "Interpret latency according to the verification_mode recorded on each row; do not treat ERROR as a mathematical failure.",
        "warning": "The 40-item challenge set is manually constructed and scope-limited, not independent. A successful response in precompiled_registry mode relies on a current build stamp and theorem declarations checked during lake build; it does not re-run Lean for each request. Errors are kept separate from mathematical verdicts.",
    }
    output = {"summary": summary, "results": results}
    Path(args.output).write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nSUMMARY")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

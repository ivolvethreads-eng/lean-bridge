# PRJ_199 — Conservative Lean Complexity-Claim Checker

A small research prototype that routes a limited set of natural-language computational-complexity claims to a registered Lean theorem candidate. The Lean kernel checks the formal candidate; the router does not establish arbitrary natural-language equivalence.

## Fast, reproducible setup

1. Install the Lean toolchain specified by `lean-toolchain` and make sure `lake` is available in the same shell used to run Python.
2. From this directory, run `lake update` once if needed, then `lake build`. The first dependency fetch/build can be slow; later Lake builds are incremental.
3. After a successful build, create a build stamp with `python scripts/prepare_runtime.py --stamp-existing-build` to reuse a fresh existing artifact, or `python scripts/prepare_runtime.py` to run `lake build` first. The stamp records hashes for the project sources and compiled `PRJ199.Research` artifact.
4. Install the Python bridge: `python -m pip install -r requirements.txt`.
5. Run the Python regression tests: `python -m pytest -q`.
6. Start without hot reload for less overhead:

   `python -m uvicorn bridge_server:app --host 127.0.0.1 --port 8000`

6. Optionally run the classifier-only preflight (this does not invoke Lean): `python scripts/router_preflight.py`. It prints the router-vs-baseline regression summary.
7. In a second terminal, run the live 40-item benchmark:

   `python benchmark_runner.py --repeat 1`

The bridge uses `lake env lean` on a small generated check file that imports the compiled `PRJ199.Research` module. It caches completed outcomes for identical theorem candidates in process memory; restart the bridge after changing source files, the Lean project, or registry. Toolchain errors are not cached.

## Endpoints

- `GET /health`
- `POST /v1/verify` with `{"claim":"SAT is NP-complete."}`
- `POST /v1/chat/completions` for an OpenAI-compatible client

The Lean toolchain is aligned with the current upstream Complexitylib V1 README (4.35.0-rc3); this still must be confirmed by a local build. The LLM fallback is disabled by default to keep the deterministic benchmark fast and repeatable. To separately evaluate LLM-assisted routing, start the bridge with `PRJ199_ENABLE_LLM_FALLBACK=1` and a compatible local Jan endpoint at `PRJ199_LLM_BASE_URL`. Report this as a separate condition.

## Result semantics

- `VERIFIED`: in default `precompiled_registry` mode, the router matched a registered claim to a precompiled theorem declaration whose source/build artifact matches a successful `lake build` stamp. The Lean kernel checked the declaration at build time, not anew per request. In `dynamic` mode, `VERIFIED` means Lean accepted a request-time theorem candidate.
- `UNVERIFIED`: Lean rejected the candidate.
- `UNSUPPORTED`: no safe theorem mapping exists in the current registry; this does not mean the claim is false.
- `ERROR`: no mathematical verdict was obtained because execution/toolchain failed.

For the quickest Windows + WSL workflow, see `docs/FAST_RUN_GUIDE.md`. See `docs/REVIEW3_BENCHMARK_PROTOCOL.md` before collecting or reporting results. The benchmark is a small constructed pilot set, not a general-purpose evaluation corpus.

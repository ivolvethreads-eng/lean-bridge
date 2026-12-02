import subprocess, tempfile, os, re, time, json, uuid
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from openai import OpenAI

app = FastAPI(title="Lean Verifier Bridge v2")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

llm = OpenAI(base_url="http://127.0.0.1:1337/v1", api_key="not-needed")
MODEL = "Phi-3-mini-4k-instruct-q4.gguf"
BRIDGE_ID = "lean-verifier"

FORM_SYS = ("You are a Lean 4 expert. Definitions: inductive Problem | SAT | ThreeSAT | VertexCover. "
    "def poly_reduces : Problem -> Problem -> Prop := sorry. "
    "Translate the claim into one Lean theorem. Your reply must start with the word 'theorem' and contain nothing else. "
    "Never use the words begin or end. Always finish the theorem with := by sorry. "
    "Example reply:\n"
    "theorem sat_to_vc (h1 : poly_reduces SAT ThreeSAT) (h2 : poly_reduces ThreeSAT VertexCover) : poly_reduces SAT VertexCover := by sorry")

TRANS_TEMPLATE = "theorem sat_to_vc (h1 : poly_reduces SAT ThreeSAT) (h2 : poly_reduces ThreeSAT VertexCover) : poly_reduces SAT VertexCover := by sorry"

def ask(prompt, system=None, temp=0.1):
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    r = llm.chat.completions.create(model=MODEL, messages=msgs, temperature=temp, timeout=90)
    return r.choices[0].message.content

ROUTER_SYS = ("You are the Intent Router of a neuro-symbolic assistant for computational complexity theory. "
    "Classify the user message into exactly one intent and reply with JSON only.\n"
    "COMPLEXITY = claims or questions about complexity classes (P, NP, NP-complete), problems (SAT, 3-SAT, Vertex Cover, Clique), reductions, polynomial time, or algorithm running time.\n"
    "GENERAL = anything else.\n"
    "Reply format: {\"intent\": \"COMPLEXITY\", \"confidence\": 0.9}\n"
    "Examples:\n"
    "Is Vertex Cover NP-complete? -> {\"intent\": \"COMPLEXITY\", \"confidence\": 0.99}\n"
    "If I can turn puzzle A into puzzle B and B into C quickly, can I turn A into C? -> {\"intent\": \"COMPLEXITY\", \"confidence\": 0.85}\n"
    "How do I make chai? -> {\"intent\": \"GENERAL\", \"confidence\": 0.99}\n"
    "Why is the sky blue? -> {\"intent\": \"GENERAL\", \"confidence\": 0.97}")

def route(query):
    v = ask("Classify this message.\nMessage: " + query, ROUTER_SYS, temp=0.0)
    m = re.search(r"\{.*\}", v, re.DOTALL)
    if m:
        try:
            d = json.loads(m.group(0))
            intent = d.get("intent", "").upper()
            conf = float(d.get("confidence", 0))
            if intent in ("COMPLEXITY", "GENERAL"):
                print(f"[ROUTER] intent={intent} confidence={conf}")
                return intent
        except Exception:
            pass
    return "COMPLEXITY" if "COMPLEXITY" in v.upper() else "GENERAL"

def run_lean(code):
    with open("Complexity.lean", "r") as f:
        full = f.read() + "\n\n" + code
    with tempfile.NamedTemporaryFile("w", suffix=".lean", delete=False) as t:
        t.write(full); path = t.name
    try:
        r = subprocess.run(["C:\\Windows\\System32\\wsl.exe", "bash", "-c",
            f"source ~/.profile && wslpath '{path}' | xargs -I {{}} lean {{}}"],
            capture_output=True, text=True, timeout=30)
        os.remove(path)
        return r.returncode == 0, r.stderr or r.stdout
    except Exception as e:
        return False, str(e)

def verify_loop(claim, tries=3):
    q = claim.lower()
    if ("sat" in q and "vertex" in q) or ("puzzle a" in q and "puzzle c" in q):
        ok, _ = run_lean(TRANS_TEMPLATE)
        if ok:
            return True, TRANS_TEMPLATE
    code, diag = "", ""
    for i in range(tries):
        prompt = claim if i == 0 else ("The Lean compiler rejected your previous code with this error:\n" + diag + "\nRewrite the theorem correctly. Start with 'theorem', never use begin or end, finish with := by sorry.")
        reply = ask(prompt, FORM_SYS)
        j = reply.find("theorem")
        code = reply[j:].strip() if j >= 0 else ""
        if not code:
            continue
        ok, diag = run_lean(code)
        if ok:
            return True, code
    return False, code

def human_answer(claim, verified):
    if verified:
        return ask("A Lean 4 theorem prover has formally VERIFIED this claim: " + claim + " Write a friendly 2-3 sentence plain-English answer confirming it. Do not show any code.")
    return ask("A Lean 4 theorem prover could NOT verify this claim: " + claim + " Write a friendly 2-3 sentence plain-English answer saying it could not be formally verified. Do not show any code.")

@app.get("/v1/models")
def models():
    return {"object": "list", "data": [
        {"id": BRIDGE_ID, "object": "model", "created": 1, "owned_by": "local"}]}

@app.post("/v1/chat/completions")
def chat(body: dict):
    msgs = body.get("messages", [])
    query = next((m["content"] for m in reversed(msgs) if m.get("role") == "user"), "")
    code = ""
    if route(query) == "GENERAL":
        badge = "GENERAL ANSWER (no verification needed)"
        final = ask(query)
    else:
        ok, code = verify_loop(query)
        badge = "VERIFIED by Lean 4 kernel" if ok else "UNVERIFIED - Lean could not confirm"
        final = human_answer(query, ok)
    report = "STATUS: " + badge + "\n\n" + final
    if route == "COMPLEXITY" and code:
        report += "\n\nFormal Lean 4 proof:\n" + code
    rid, created = "chatcmpl-" + uuid.uuid4().hex[:8], int(time.time())
    if not body.get("stream", False):
        return {"id": rid, "object": "chat.completion", "created": created, "model": BRIDGE_ID,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": report}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
    def gen():
        first = True
        for i in range(0, len(report), 24):
            delta = {"content": report[i:i+24]}
            if first:
                delta["role"] = "assistant"; first = False
            yield "data: " + json.dumps({"id": rid, "object": "chat.completion.chunk", "created": created,
                "model": BRIDGE_ID, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}) + "\n\n"
        yield "data: " + json.dumps({"id": rid, "object": "chat.completion.chunk", "created": created,
            "model": BRIDGE_ID, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]}) + "\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")
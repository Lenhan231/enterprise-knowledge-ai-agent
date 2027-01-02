"""TRIAL ONLY, never on main: can an open-weight model on a plain CPU turn a chart into a table?"""
import base64, json, re, subprocess, sys, time, urllib.request
from pathlib import Path

IMAGE = re.search(r"ghcr\.io/ggml-org/llama\.cpp:server@sha256:\w+", Path("docker-compose.yml").read_text())[0]
FILES = Path(__file__).with_name("trial_charts")
TRUTH = {"a": ["412", "286", "173", "298"], "b": ["38", "27", "21", "14"], "c": ["120", "164", "205", "251", "310", "287", "266", "239"], "d": ["45", "32", "67", "19"], "g": ["300", "150", "450"]}
MODELS = {
    "paddle": ("PaddlePaddle/PaddleOCR-VL-1.6-GGUF", "PaddleOCR-VL-1.6-GGUF.gguf", "PaddleOCR-VL-1.6-GGUF-mmproj.gguf", "Chart Recognition:"),
    "qwen": ("unsloth/Qwen3.5-2B-GGUF", "Qwen3.5-2B-Q4_K_M.gguf", "mmproj-BF16.gguf", "Turn this chart into a table with one row per category and one column per series, cells separated by |. Keep every number exactly as printed. Return only the table."),
}


def shell(command):
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


repo, weights, eyes, prompt = MODELS[sys.argv[1]]
Path("/tmp/m").mkdir(exist_ok=True)
for name in (weights, eyes):
    subprocess.run(["curl", "-sSfL", "-o", f"/tmp/m/{name}", f"https://huggingface.co/{repo}/resolve/main/{name}"], check=True)
print("TRIAL [vision]", sys.argv[1], shell("ls -l /tmp/m | awk '{print $5,$9}' | tr '\\n' ' '"), "sha", shell("sha256sum /tmp/m/* | cut -c1-16 | tr '\\n' ' '"), flush=True)
subprocess.run(f"docker run -d --name eyes -p 8099:8080 -v /tmp/m:/m:ro {IMAGE} -m /m/{weights} --mmproj /m/{eyes} --host 0.0.0.0 --port 8080 -c 8192 -np 1 --jinja", shell=True, check=True)
for _ in range(120):
    try:
        urllib.request.urlopen("http://localhost:8099/health", timeout=3); break
    except Exception:
        time.sleep(2)
for name, numbers in TRUTH.items():
    url = "data:image/png;base64," + base64.b64encode((FILES / f"crop_{name}.png").read_bytes()).decode()
    body = {"temperature": 0, "max_tokens": 600, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}, {"type": "text", "text": prompt}]}]}
    started = time.monotonic()
    try:
        reply = json.loads(urllib.request.urlopen(urllib.request.Request("http://localhost:8099/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=600).read())
        text, usage = reply["choices"][0]["message"]["content"], reply.get("usage")
    except Exception as error:
        text, usage = repr(error) + (error.read().decode()[:300] if hasattr(error, "read") else ""), None
    print(f"TRIAL [vision {sys.argv[1]} {name}] ({time.monotonic() - started:.0f} s) numbers found {sum(n in text for n in numbers)}/{len(numbers)} memory {shell('docker stats --no-stream --format {{.MemUsage}} eyes')} {usage} => {text[:900]!r}", flush=True)
print(shell("docker logs --tail 15 eyes 2>&1"))

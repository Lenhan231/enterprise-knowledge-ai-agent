"""TRIAL ONLY, never on main: which copy of the open-weight chart reader is quick and right on a plain CPU?"""
import base64, io, json, re, subprocess, sys, time, urllib.request
from pathlib import Path
from PIL import Image

IMAGE = re.search(r"ghcr\.io/ggml-org/llama\.cpp:server@sha256:\w+", Path("docker-compose.yml").read_text())[0]
FILES = sorted(Path(__file__).with_name("trial_charts16").glob("*.png"))
OFFICIAL, SMALL = "PaddlePaddle/PaddleOCR-VL-1.6-GGUF", "LunarOilRig/PaddleOCR-VL-1.6-GGUF-Q4"
MODELS = {
    "official": ((OFFICIAL, "PaddleOCR-VL-1.6-GGUF.gguf"), (OFFICIAL, "PaddleOCR-VL-1.6-GGUF-mmproj.gguf")),
    "eyes-q8": ((OFFICIAL, "PaddleOCR-VL-1.6-GGUF.gguf"), (SMALL, "mmproj-Q8_0.gguf")),
    "q4": ((SMALL, "PaddleOCR-VL-1.6-Q4_K_M.gguf"), (SMALL, "mmproj-Q8_0.gguf")),
}
variant, arm = sys.argv[1], subprocess.run(["uname", "-m"], capture_output=True, text=True).stdout.strip() == "aarch64"


def shell(command):
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


Path("/tmp/m").mkdir(exist_ok=True)
for repo, name in MODELS[variant]:
    subprocess.run(["curl", "-sSfL", "-o", f"/tmp/m/{name}", f"https://huggingface.co/{repo}/resolve/main/{name}"], check=True)
weights, eyes = (name for _, name in MODELS[variant])
subprocess.run(f"docker run -d --name eyes -p 8099:8080 -v /tmp/m:/m:ro {IMAGE} -m /m/{weights} --mmproj /m/{eyes} --host 0.0.0.0 --port 8080 -c 4096 -np 1 --jinja", shell=True, check=True)
for _ in range(120):
    try:
        urllib.request.urlopen("http://localhost:8099/health", timeout=3); break
    except Exception:
        time.sleep(2)
print(shell("docker logs eyes 2>&1 | grep -iE 'system_info|load_backend|CPU' | head -5"), flush=True)
began = time.monotonic()
for side in (1000, 700):
    for file in FILES:
        if arm and time.monotonic() - began > 840:
            continue
        image = Image.open(file).convert("RGB"); image.thumbnail((side, side)); png = io.BytesIO(); image.save(png, "PNG")
        body = {"temperature": 0, "max_tokens": 500, "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()}}, {"type": "text", "text": "Chart Recognition:"}]}]}
        started = time.monotonic()
        try:
            reply = json.loads(urllib.request.urlopen(urllib.request.Request("http://localhost:8099/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=600).read())
            text, tokens = reply["choices"][0]["message"]["content"], reply["usage"]["prompt_tokens"]
        except Exception as error:
            text, tokens = repr(error), 0
        print("TRIAL [eyes] " + json.dumps({"variant": variant, "arm": arm, "side": side, "chart": file.stem, "seconds": round(time.monotonic() - started, 1), "tokens": tokens, "text": text}, ensure_ascii=False), flush=True)
print("TRIAL [memory]", variant, shell("docker stats --no-stream --format {{.MemUsage}} eyes"), flush=True)

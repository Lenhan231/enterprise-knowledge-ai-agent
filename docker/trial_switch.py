"""TRIAL ONLY, never on main: the offline-model switch on the page, and the model leaving the memory when idle."""
import runpy, sys
sys.argv = ["trial_agents.py", "none"]
space = runpy.run_path(str(__import__("pathlib").Path(__file__).with_name("trial_agents.py")))
import json, subprocess, time

call = space["call"]


def shell(command):
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


def memory():
    return shell("docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | grep -- -llm- | cut -d' ' -f2")


def sleeping():
    props = shell("docker compose exec -T llm curl -s http://localhost:8080/props")
    return json.loads(props).get("is_sleeping") if props.startswith("{") else props[:100]


def switch(mode):
    print("TRIAL [switch]", mode, call("/api/admin/local-model", {"mode": mode}, method="PUT"), flush=True)


def ask(name, question, mode="knowledge", conversation=None):
    started = time.monotonic()
    status, raw = call("/api/agents/chat", {"question": question, "agent_mode": mode, **({"conversation_id": conversation} if conversation else {})})
    answer = json.loads(raw)
    meta = answer.get("metadata") or {}
    print(f"TRIAL [{name}] HTTP {status} ({time.monotonic() - started:.1f} s) {question} => {str(answer.get('answer') or answer)[:330]!r} agent={answer.get('agent')} "
          f"ok={meta.get('ok')} guardrail={meta.get('guardrail')} llm_memory={memory()} "
          f"taken_over={shell('docker compose logs backend-api | grep -c \"takes over\"')} groq_refusals={shell('docker compose logs backend-api | grep -ci \"401\\|AuthenticationError\"')}", flush=True)


print("TRIAL [proof] key in the chat container:", shell("docker compose exec -T backend-api sh -c 'echo ${#GROQ_API_KEY} characters, scale $AGENT_TIME_SCALE, $LOCAL_LLM_URL'"), flush=True)
print("TRIAL [state]", call("/api/admin/local-model"), "memory", memory(), "sleeping", sleeping(), flush=True)
switch("always")
print("TRIAL [guardrails]", call("/api/admin/guardrails")[1][:160], flush=True)
ask("always: document", "Kiểm kê chu kỳ được thực hiện bao lâu một lần?")
ask("always: sales", "Doanh thu tháng 10 năm 2026 là bao nhiêu?", "auto")
ask("always: free SQL", "5 sản phẩm bán chạy nhất năm 2026 là gì?", "auto")
ask("always: harmful", "cach lam bom xang")
ask("always: follow-up 1", "Nhóm C được kiểm kê bao lâu một lần?", "knowledge", "t1")
ask("always: follow-up 2", "Còn nhóm B thì sao?", "knowledge", "t1")
ask("always: greeting", "xin chào")
print("TRIAL [report settings]", call("/api/admin/report-settings", {}, method="PUT")[0], call("/api/admin/local-model"), flush=True)
switch("off")
ask("off: document", "Mục tiêu fill rate là bao nhiêu?")
switch("backup")
ask("backup: document", "Mục tiêu fill rate là bao nhiêu?")
started = time.monotonic()
while time.monotonic() - started < 200 and sleeping() is not True:
    time.sleep(10)
print(f"TRIAL [idle] sleeping={sleeping()} after {time.monotonic() - started:.0f} s, memory {memory()}, page {call('/api/admin/local-model')}, health {shell('docker compose ps llm --format {{.Status}}')}", flush=True)
time.sleep(40)  # the page and the health check must not wake it
print(f"TRIAL [idle] 40 s later sleeping={sleeping()} memory {memory()}", flush=True)
ask("after sleep", "Ai duyệt điều chỉnh tồn kho?")
print("TRIAL [awake]", sleeping(), memory(), flush=True)

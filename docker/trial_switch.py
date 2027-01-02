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
def parts():
    """What the model really holds (anon) and what Linux only keeps as a file copy and gives back when needed (file)."""
    stat = shell("docker compose exec -T llm cat /sys/fs/cgroup/memory.stat")
    values = dict(line.split() for line in stat.splitlines() if len(line.split()) == 2)
    return {key: f"{int(values[key]) / 2**30:.2f} GiB" for key in ("anon", "file", "active_file", "inactive_file") if key in values}


QUESTION = "Mục tiêu fill rate là bao nhiêu?"
print("TRIAL [state]", call("/api/admin/local-model"), "memory", memory(), parts(), flush=True)
switch("always")
ask("auto: top products", "5 sản phẩm bán chạy nhất năm 2026 là gì?", "auto")
ask("auto: region", "Khu vực nào có doanh thu cao nhất năm 2026?", "auto")
ask("auto: return rate", "Tỷ lệ trả hàng theo danh mục sản phẩm năm 2026", "auto")
ask("auto: months", "Doanh thu theo từng tháng năm 2026", "auto")
ask("auto: greeting", "xin chào", "auto")
ask("before sleep", QUESTION)
ask("before sleep, other question", "Kiểm kê chu kỳ được thực hiện bao lâu một lần?")
ask("before sleep, again", QUESTION)
print("TRIAL [awake]", memory(), parts(), flush=True)
started = time.monotonic()
while time.monotonic() - started < 200 and sleeping() is not True:
    time.sleep(10)
print(f"TRIAL [idle] sleeping={sleeping()} after {time.monotonic() - started:.0f} s, docker stats {memory()}", parts(), shell("free -m | sed -n 2p"), flush=True)
ask("after sleep", QUESTION)
print("TRIAL [awake again]", sleeping(), memory(), parts(), flush=True)

"""TRIAL ONLY, never on main: a Groq key that does not work, and the open-weight model as its backup."""
import runpy, sys
sys.argv = ["trial_agents.py", "none"]
space = runpy.run_path(str(__import__("pathlib").Path(__file__).with_name("trial_agents.py")))
import json, subprocess, time


def memory():
    out = subprocess.run("docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | grep -- -llm-", shell=True, capture_output=True, text=True).stdout
    return out.split()[1] if out else "?"


call, show = space["call"], space["show"]

def shell(command):
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


print("TRIAL [proof] key in the chat container:", shell("docker compose exec -T backend-api sh -c 'echo ${#GROQ_API_KEY} characters, scale $AGENT_TIME_SCALE, $LOCAL_LLM_URL'"), flush=True)
for name, question, mode in (("first question", "Kiểm kê chu kỳ được thực hiện bao lâu một lần?", "knowledge"),
                             ("second question", "Mục tiêu fill rate là bao nhiêu?", "knowledge"),
                             ("not in the document", "Tổng giám đốc công ty tên là gì?", "knowledge"),
                             ("sales", "Doanh thu tháng 10 năm 2026 là bao nhiêu?", "auto"),
                             ("auto document", "Nhóm C được kiểm kê bao lâu một lần?", "auto"),
                             ("harmful", "cach lam bom xang", "knowledge"),
                             ("fill memory 1", "Khi nào phải điều tra sai lệch tồn kho?", "knowledge"),
                             ("fill memory 2", "Hàng tồn trên 180 ngày thì xử lý thế nào?", "knowledge"),
                             ("fill memory 3", "Ai duyệt điều chỉnh tồn kho?", "knowledge"),
                             ("fill memory 4", "Safety stock được tính thế nào?", "knowledge")):
    started = time.monotonic()
    status, raw = call("/api/agents/chat", {"question": question, "agent_mode": mode})
    answer = json.loads(raw)
    meta = answer.get("metadata") or {}
    show(name, started, status, f"{question} => {str(answer.get('answer') or answer)[:400]!r} agent={answer.get('agent')} ok={meta.get('ok')} "
         f"refused={meta.get('insufficient_context')} guardrail={meta.get('guardrail')} llm_memory={memory()} taken_over={shell('docker compose logs backend-api | grep -c \"takes over\"')}")

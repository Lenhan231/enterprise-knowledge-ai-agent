"""TRIAL ONLY, never on main: charts on a clean machine without any key. read1/read2: charts inside documents; draw: charts the app makes."""
import runpy, sys
SHARD = sys.argv[1]
sys.argv = ["trial_agents.py", "none"]
space = runpy.run_path(str(__import__("pathlib").Path(__file__).with_name("trial_agents.py")))
import json, subprocess, time, uuid
from pathlib import Path

call, chat = space["call"], space["chat"]
FILES = Path(__file__).with_name("trial_charts")


def shell(command):
    return subprocess.run(command, shell=True, capture_output=True, text=True).stdout.strip()


def sql(text):
    return shell(f'docker compose exec -T db psql -U postgres -At -c "{text}"')


print("TRIAL [proof] keys in document-processing:", shell("docker compose exec -T document-processing sh -c 'echo groq=${#GROQ_API_KEY} openparser=${#OPEN_PARSER_API_KEY} gemini=${#GEMINI_API}'"), flush=True)
for _ in range(60):  # the page does not wait for this container
    if "healthy" in shell("docker inspect -f '{{.State.Health.Status}}' $(docker compose ps -q charts)"):
        break
    time.sleep(5)
print("TRIAL [charts container]", shell("docker compose ps charts --format '{{.Status}}'; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | grep -- -charts-; docker compose exec -T charts du -sh /models | cut -f1").replace("\n", " ; "), flush=True)
CASES = {
    "read1": (("1_scan_bar.pdf", "Chi nhánh Cần Thơ có bao nhiêu đơn hàng trong quý 3/2026?", "173"),
              ("2_digital_pie_picture.pdf", "Kho bãi chiếm bao nhiêu phần trăm chi phí logistics năm 2026?", "27"),
              ("3_digital_line_vector.pdf", "Quý 3 năm 2026 kênh trực tuyến có bao nhiêu khách hàng mới?", "205")),
    "read2": (("4_picture.docx", "Tháng 11/2026 nhóm giày có bao nhiêu khiếu nại?", "67"),
              ("5_native.pptx", "Tỷ lệ giao hàng đúng hẹn tháng 2/2026 là bao nhiêu?", "88"),
              ("6_scan_bar_no_labels.pdf", "Kho Trung còn trống bao nhiêu m2?", "150")),
}
for name, question, expected in CASES.get(SHARD, ()):
    file, boundary, started = FILES / name, uuid.uuid4().hex, time.monotonic()
    fields = {"title": file.stem, "document_type": "report", "domain": "operations", "allowed_roles": "admin"}
    body = b"".join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode() + file.read_bytes() + f"\r\n--{boundary}--\r\n".encode())
    status, raw = call("/api/documents/upload", body, f"multipart/form-data; boundary={boundary}")
    answer = json.loads(raw) if raw[:1] == b"{" else {}
    document = answer.get("document_id") or (answer.get("document") or {}).get("id")
    while time.monotonic() - started < 600 and not (stored := sql(f"select string_agg(content, ' ## ') from public.document_parser_chunks where document_id = '{document}'")):
        time.sleep(3)
    print(f"TRIAL [read {name}] HTTP {status} ({time.monotonic() - started:.0f} s) stored text: {stored[:1500]!r} {'' if stored else raw[:400]}", flush=True)
    print("TRIAL [chart elements]", sql(f"select distinct metadata->>'element_type', metadata->>'parser', metadata->>'text_extraction_method', metadata->>'chart_recognition_model' from public.document_parser_chunks where document_id = '{document}'").replace("\n", " ; "), flush=True)
    time.sleep(8)  # embeddings
    for turn in range(2):
        begun = time.monotonic()
        status, raw = call("/api/agents/chat", {"question": question, "agent_mode": "knowledge"})
        reply = json.loads(raw); meta = reply.get("metadata") or {}
        print(f"TRIAL [ask {name}] {'RIGHT' if expected in str(reply.get('answer')) else 'WRONG'} ({time.monotonic() - begun:.0f} s) {question} (expected {expected}) => {str(reply.get('answer'))[:500]!r} ok={meta.get('ok')} sources={[e.get('source') for e in reply.get('evidence', [])]}", flush=True)
print("TRIAL [memory right after]", shell("free -m | sed -n 2p; grep HugePages_Total /proc/meminfo; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'").replace("\n", " ; "), flush=True)
print("TRIAL [killed for memory]", shell("sudo dmesg | grep -ciE 'out of memory|oom-kill'; docker ps -aq | xargs docker inspect -f '{{.Name}} oom={{.State.OOMKilled}} restarts={{.RestartCount}}' | grep -v 'oom=false restarts=0'").replace("\n", " ; "), flush=True)
time.sleep(75)
print("TRIAL [charts after a minute of rest]", shell("docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | grep -- -charts-; docker compose logs --no-color charts | grep -i sleep | tail -2").replace("\n", " ; "), flush=True)
print("TRIAL [memory]", shell("free -m | sed -n 2p; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | grep -E -- '-(charts|llm|document-processing)-'").replace("\n", " ; "), flush=True)
if SHARD == "draw":
    chat("greeting", "hi", "auto")
    started = time.monotonic()
    status, raw = call("/api/dashboards/overview")
    board = json.loads(raw)
    print(f"TRIAL [home charts] HTTP {status} ({time.monotonic() - started:.1f} s) status={board['dashboard']['status']} tiles={[(t['kind'], t['title']) for t in board['dashboard']['tiles']]} svg={board['html'].count('<svg')} html={len(board['html'])}", flush=True)
    for question in ("Doanh thu theo tháng năm 2026, biểu đồ đường", "Vẽ biểu đồ cột lợi nhuận gộp theo tháng năm 2026", "Tồn kho theo danh mục sản phẩm, biểu đồ cột", "Cơ cấu tồn kho theo danh mục, biểu đồ tròn",
                     "Doanh thu theo danh mục sản phẩm năm 2026, biểu đồ cột", "Top 5 sản phẩm bán chạy nhất năm 2026, biểu đồ cột"):
        started = time.monotonic()
        status, raw = call("/api/dashboards", {"description": question})
        saved = json.loads(raw) if raw[:1] == b"{" else {}
        board = saved.get("dashboard") or {}
        print(f"TRIAL [dashboard] HTTP {status} ({time.monotonic() - started:.0f} s) {question} => tiles={[(t['kind'], t['title']) for t in board.get('tiles', [])]} rows={[len(r['payload'].get('rows') or []) for r in board.get('results', [])]} "
              f"status={board.get('status')} svg={(saved.get('html') or '').count('<svg')} {'' if board else raw[:400]}", flush=True)
    chat("chart in chat", "Vẽ biểu đồ doanh thu theo tháng năm 2026", "auto")
    for question in ("Báo cáo doanh thu tháng 5/2026", "Báo cáo tồn kho tháng 5/2026"):
        started = time.monotonic()
        status, raw = call("/api/reports", {"question": question})
        report = (json.loads(raw) if raw[:1] == b"{" else {}).get("document")
        pdf = call(f"/api/reports/{report['id']}/pdf?revision={report['revision']}") if report else (0, b"")
        print(f"TRIAL [report charts] HTTP {status} ({time.monotonic() - started:.0f} s) {question} status={report and report['status']} pdf={pdf[0]} {len(pdf[1])} bytes chart words in json={raw.count(b'chart')}", flush=True)
if SHARD == "read2":  # with a key, or on a server, the reader must sleep and download nothing
    for name in ("GROQ_API_KEY", "OPEN_PARSER_API_KEY", "DATABASE_URL"):
        shell("docker compose rm -sf charts; docker volume rm $(docker volume ls -q | grep chart_model_cache)")
        shell(f"{name}=x docker compose up -d --no-deps charts"); time.sleep(12)
        print(f"TRIAL [asleep with {name}]", shell("docker compose top charts | tail -1 | cut -c1-120; docker compose exec -T charts du -sh /models; docker compose ps charts --format '{{.Status}}'").replace("\n", " ; "), flush=True)

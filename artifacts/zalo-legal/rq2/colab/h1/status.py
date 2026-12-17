import subprocess
log = open("/content/driver.log", errors="replace").read()
seeds = [l for l in log.splitlines() if l.startswith("SEED")]
print("STATUS", "DONE" if "ALL DONE" in log else ("FAIL" if ("Traceback" in log or "AssertionError" in log) else "RUN"), seeds)

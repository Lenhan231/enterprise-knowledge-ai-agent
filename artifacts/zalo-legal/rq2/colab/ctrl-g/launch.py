import subprocess, sys
subprocess.Popen(f"nohup {sys.executable} /content/driver.py > /content/driver.log 2>&1 &", shell=True, start_new_session=True)
print("launched")

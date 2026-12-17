import subprocess
print(subprocess.run("tail -c 1500 /content/driver.log; echo; ls /content", shell=True, capture_output=True, text=True).stdout)

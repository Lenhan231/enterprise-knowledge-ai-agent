import runpy, sys
sys.argv = ["run_kernel.py", *"--models aiteam e5base".split()]
import glob
hits = glob.glob("/kaggle/input/**/artifacts/zalo-legal/rq2/kaggle/run_kernel.py", recursive=True)
if not hits:  # archive not unpacked by Kaggle
    import shutil
    shutil.unpack_archive(glob.glob("/kaggle/input/**/zalo-rq2-code.zip", recursive=True)[0], "/tmp/src")
    hits = ["/tmp/src/artifacts/zalo-legal/rq2/kaggle/run_kernel.py"]
runpy.run_path(hits[0], run_name="__main__")

#!/usr/bin/env python3
"""Data-free isolated import diagnostics for the Kaggle RQ1 runtime."""
import argparse
import importlib.metadata as metadata
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MODULES = ("full_engine", "torch", "torchvision", "torchvision._meta_registrations",
           "transformers", "sentence_transformers", "numpy", "scipy", "pydantic", "huggingface_hub")
DISTS = ("torch", "torchvision", "transformers", "sentence-transformers", "numpy", "scipy",
         "pydantic", "huggingface-hub", "safetensors", "tokenizers", "sympy", "typing-extensions")
CHILD = r'''import importlib,json,re,sys,traceback
mod=sys.argv[1]
def node(exc):
 name=getattr(exc,"name",None)
 if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*",name): name="unknown"
 frames=[{"line":f.lineno,"function":f.name} for f in traceback.extract_tb(exc.__traceback__)[-12:]]
 return {"class":type(exc).__name__,"module":name,"frames":frames}
def chain(exc,attr):
 result=[]; seen=set(); cur=getattr(exc,attr,None)
 while cur is not None and id(cur) not in seen and len(result)<8:
  seen.add(id(cur)); result.append(node(cur)); cur=getattr(cur,attr,None)
 return result
try:
 importlib.import_module(mod); out={"module":mod,"status":"ok"}
except BaseException as exc:
 out={"module":mod,"status":"error","exception":node(exc),"cause_chain":chain(exc,"__cause__"),"context_chain":chain(exc,"__context__")}
print(json.dumps(out,sort_keys=True))
'''

def probe(module, env=None):
    if env is None:
        import os
        env = os.environ.copy()
        runner_dir = str(Path(__file__).resolve().parent)
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = runner_dir if not existing else runner_dir + os.pathsep + existing
    proc = subprocess.run([sys.executable, "-c", CHILD, module], capture_output=True, text=True, env=env)
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {"module": module, "status": "error", "exception": {"class": "ProbeProtocolError", "module": "unknown", "frames": []}, "cause_chain": [], "context_chain": []}

def smoke():
    assert probe("json")["status"] == "ok"
    assert probe("full_engine")["status"] == "ok"
    missing = probe("rq1_missing_module_fixture")
    assert missing["exception"]["class"] == "ModuleNotFoundError" and missing["exception"]["module"] == "rq1_missing_module_fixture"
    with tempfile.TemporaryDirectory() as directory:
        Path(directory, "rq1_chain_fixture.py").write_text("try:\n import rq1_missing_inner_fixture\nexcept ModuleNotFoundError as exc:\n raise ImportError('fixture') from exc\n")
        import os
        env = os.environ.copy(); env["PYTHONPATH"] = directory
        chained = probe("rq1_chain_fixture", env)
        assert chained["exception"]["class"] == "ImportError"
        assert chained["cause_chain"][0]["class"] == "ModuleNotFoundError"
        assert chained["cause_chain"][0]["module"] == "rq1_missing_inner_fixture"
    print("IMPORT_DIAGNOSTICS_SMOKE_OK")

def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--smoke",action="store_true"); args=parser.parse_args()
    if args.smoke: smoke(); return
    versions={}; missing=[]
    for name in DISTS:
        try: value=metadata.version(name)
        except metadata.PackageNotFoundError: missing.append(name); continue
        if re.fullmatch(r"[A-Za-z0-9.+_-]{1,40}",value): versions[name]=value
    print("PYTHON_VERSION",sys.version.split()[0])
    print("PACKAGE_VERSIONS",json.dumps(versions,sort_keys=True))
    print("MISSING_PACKAGES",json.dumps(missing))
    failed=False
    for module in MODULES:
        result=probe(module); failed |= result["status"] != "ok"
        print("IMPORT_DIAGNOSTIC",json.dumps(result,sort_keys=True))
    sys.exit(1 if failed else 0)

if __name__ == "__main__": main()

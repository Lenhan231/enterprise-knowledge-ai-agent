"""Dựng môi trường theo docker/Dockerfile.document-processing của main (bản CPU) rồi chạy parse_upload.py."""
import glob, os, subprocess, tarfile, threading
from pathlib import Path
SHARD = "@@SHARD@@"
W = Path("/kaggle/tmp/pkg"); W.mkdir(parents=True, exist_ok=True)
tgz = glob.glob("/kaggle/input/**/rq5luat-upload.tgz", recursive=True)
if tgz:
    tarfile.open(tgz[0]).extractall(W)
else:
    W = Path(glob.glob("/kaggle/input/**/parse_upload.py", recursive=True)[0]).parent
print(W, os.listdir(W), flush=True)
sh = lambda c: subprocess.run(c, shell=True, check=True, executable="/bin/bash")
sh("apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends libgomp1 libgl1 libglib2.0-0 "
   "tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd tesseract-ocr-vie libreoffice-writer-nogui fonts-liberation > /dev/null")
sh("pip install -q uv && uv python install 3.11 && uv venv -q --python 3.11 /opt/dp && uv venv -q --python 3.11 /opt/images")
P = "uv pip install -q --python /opt/dp/bin/python "
sh(P + "--index-url https://download.pytorch.org/whl/cpu torch==2.10.0 torchvision==0.25.0")
sh(P + "'fastapi>=0.115' docling==2.129.0 rapidocr==3.9.2 'onnxruntime>=1.18,<2' paddlepaddle==3.3.1 'paddleocr[doc-parser]==3.7.0' "
   "'setuptools<81' 'langchain-text-splitters>=1.0.0' vietocr==0.3.13 opencv-python-headless openai==2.41.0 pymupdf==1.27.2.3 "
   "'psycopg[binary]' python-dotenv pgvector sqlglot langchain-core httpx")
sh("uv pip install -q --python /opt/images/bin/python pillow==12.3.0 pillow-heif==1.8.0")
sh("uv pip freeze --python /opt/dp/bin/python > /kaggle/working/freeze.txt; which soffice tesseract")
env = {**os.environ, "DOCUMENT_PROCESSING_OCR_ENGINE": "vietocr", "DOCUMENT_PROCESSING_IMAGE_PYTHON": "/opt/images/bin/python",
       "DOCUMENT_PROCESSING_VIETOCR_REPO_ID": "lenhanm1/enterprise-printed-ocr-vietocr-tesseract",
       "DOCUMENT_PROCESSING_VIETOCR_FILENAME": "vietocr/vgg-seq2seq-enterprise-print.pth",
       "DOCUMENT_PROCESSING_VIETOCR_REVISION": "6deb1cb10ecbf240aead77525e80aa4c58adfb23",
       "DOCUMENT_PROCESSING_VIETOCR_CONFIG": "vgg_seq2seq", "PYTHONUNBUFFERED": "1", "MPLBACKEND": "agg"}
env.pop("PYTHONPATH", None)
subprocess.run(["/opt/dp/bin/python", f"{W}/parse_upload.py", "--src", f"{W}/prod-src", "--files", f"{W}/files", "--documents", f"{W}/documents.csv",
                "--out", "/kaggle/working/parsed", "--docs", SHARD], env=env, check=True)

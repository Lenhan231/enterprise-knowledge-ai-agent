"""Tải lại các file trong documents.csv chưa có trong files/ và kiểm sha256.

Repo chỉ để link, không chứa file: chạy `python3 lay_file.py` trước make_chunks.py để có đủ 100 file.
"""
import csv, hashlib, os, subprocess, sys, time, urllib.parse

here = os.path.dirname(os.path.abspath(__file__))
os.makedirs(os.path.join(here, 'files'), exist_ok=True)
bad = 0
for d in csv.DictReader(open(os.path.join(here, 'documents.csv'), encoding='utf-8')):
    f = os.path.join(here, 'files', d['file_name'])
    if not os.path.exists(f):
        p = urllib.parse.urlsplit(d['source_url'])
        url = urllib.parse.urlunsplit((p.scheme, p.netloc, urllib.parse.quote(urllib.parse.unquote(p.path), safe='/;()$,'), p.query, ''))
        subprocess.run(['curl', '-sSL', '-A', 'Mozilla/5.0', '-m', '120', '-o', f, url])
        time.sleep(2)
    ok = os.path.exists(f) and hashlib.sha256(open(f, 'rb').read()).hexdigest() == d['sha256']
    if not ok:
        bad += 1
        print('LỖI', d['doc_id'], d['source_url'])
print('OK' if not bad else f'{bad} file tải lỗi hoặc đã bị nguồn thay đổi')
sys.exit(1 if bad else 0)

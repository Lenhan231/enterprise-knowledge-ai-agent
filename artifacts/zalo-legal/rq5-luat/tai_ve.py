import sys, os, time, hashlib, urllib.parse, subprocess, json
urls=[l.strip() for l in open(sys.argv[1]) if l.strip()]
out=sys.argv[2]; os.makedirs(out,exist_ok=True)
log=open(os.path.join(out,'log.jsonl'),'a')
for u in urls:
    p=urllib.parse.urlsplit(u)
    q=urllib.parse.quote(urllib.parse.unquote(p.path),safe='/;()$,')
    url=urllib.parse.urlunsplit((p.scheme,p.netloc,q,p.query,''))
    h=hashlib.sha1(u.encode()).hexdigest()[:10]; f=os.path.join(out,h+'.bin')
    r=subprocess.run(['curl','-sSL','-A','Mozilla/5.0','-m','90','-o',f,'-w','%{http_code} %{content_type}',url],capture_output=True,text=True)
    sz=os.path.getsize(f) if os.path.exists(f) else 0
    magic=open(f,'rb').read(8).hex() if sz else ''
    rec=dict(url=u,file=h,status=r.stdout,size=sz,magic=magic,err=r.stderr[-200:])
    log.write(json.dumps(rec,ensure_ascii=False)+'\n'); log.flush()
    print(rec['status'],sz,magic[:8],u[-70:])
    time.sleep(2)

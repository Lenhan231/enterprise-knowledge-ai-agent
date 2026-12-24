import html,re
C={'blue':('#EAF2FC','#2F6FBF'),'white':('#FFFFFF','#8A94A3'),'grey':('#F1F3F6','#5D6877'),'orange':('#FDF1E3','#C47A1E'),'green':('#EAF6EE','#3C8A5A'),'navy':('#16325C','#16325C')}
class F:
    def __init__(s,w,h): s.w,s.h,s.o,s.b=w,h,[],{}
    def box(s,k,x,y,w,h,title,lines=(),c='blue',dash=False):
        f,st=C[c]; s.b[k]=(x,y,w,h)
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{f}" stroke="{st}" stroke-width="1.6"{" stroke-dasharray=\"6 4\"" if dash else ""}/>')
        n=len(lines); tot=(20 if title else 0)+n*19; ty=y+(h-tot)/2+15
        col='#fff' if c=='navy' else '#13233A'
        if title: s.o.append(f'<text x="{x+w/2}" y="{ty}" class="t" fill="{col}" data-w="{w-12}">{html.escape(title)}</text>'); ty+=20
        for l in lines: s.o.append(f'<text x="{x+w/2}" y="{ty}" class="l" fill="{"#fff" if c=="navy" else "#3C4A5E"}" data-w="{w-12}">{html.escape(l)}</text>'); ty+=19
    def group(s,x,y,w,h,label):
        s.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="#FAFBFD" stroke="#B9C3D1" stroke-width="1.4"/><text x="{x+12}" y="{y+20}" class="g">{html.escape(label)}</text>')
    def line(s,pts,dash=False,label=None,at=None,anchor='middle',both=False):
        s.o.append(f'<polyline points="{" ".join(f"{a},{b}" for a,b in pts)}" fill="none" stroke="#44546A" stroke-width="1.8" marker-end="url(#a)"{" marker-start=\"url(#b)\"" if both else ""}{" stroke-dasharray=\"5 4\"" if dash else ""}/>')
        if label: s.o.append(f'<text x="{at[0]}" y="{at[1]}" class="e" text-anchor="{anchor}">{html.escape(label)}</text>')
    def html(s): return f'''<html><body style="margin:0;background:#fff"><svg xmlns="http://www.w3.org/2000/svg" width="{s.w}" height="{s.h}" viewBox="-12 0 {s.w+12} {s.h}"><defs>
<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path d="M0 0L10 5L0 10z" fill="#44546A"/></marker>
<marker id="b" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto"><path d="M10 0L0 5L10 10z" fill="#44546A"/></marker></defs>
<style>text{{font-family:Inter}} .t{{font-size:16px;font-weight:700;text-anchor:middle}} .l{{font-size:14.5px;text-anchor:middle}} .g{{font-size:14.5px;font-weight:700;fill:#16325C}} .e{{font-size:13.5px;fill:#44546A;paint-order:stroke;stroke:#fff;stroke-width:4px}}</style>{"".join(s.o)}</svg></body></html>'''

# 5.1 system
f=F(880,716)
f.box('u',10,14,150,62,'User',['employee or admin'],'white')
f.box('w',230,14,640,62,'Web workspace (static site on Vercel)',['chat, upload, configuration, monitoring; switches server if one is down'],'white')
f.line([(160,45),(230,45)],both=True)
f.group(10,122,640,434,'Backend server (Docker Compose)')
f.box('api',50,154,580,82,'Backend API (FastAPI)',['sign-in and roles, upload, chunking and indexing,','Knowledge Agent, streamed answers, settings'],'navy')
f.line([(340,76),(340,154)],both=True,label='HTTPS, JSON web token',at=(352,106),anchor='start')
f.box('dp',50,300,190,102,'Document processing',['layout, tables, OCR;','separate container for','quick PDF text'])
f.box('em',256,300,170,102,'Embedding service',['one encoder for','passages and','questions'])
f.box('re',470,300,160,102,'Retrieval service',['vector search,','role filter,','top candidates'])
f.box('rr',470,456,160,82,'Reranker service',['cross-encoder,','MaxP windows'])
f.box('cw',50,456,190,82,'Chunking worker',['only for files handed','over as parsed'],dash=True)
f.line([(145,236),(145,300)],both=True,label='file, parsed text',at=(153,272),anchor='start')
f.line([(342,236),(342,300)],both=True,label='passages',at=(350,272),anchor='start')
f.line([(550,236),(550,300)],both=True,label='question',at=(558,272),anchor='start')
f.line([(470,351),(426,351)],both=True)
f.line([(550,402),(550,456)],both=True,label='30 passages, scores',at=(542,434),anchor='end')
f.box('llm',700,154,170,82,'Groq API',['language models for','answers and rewriting'],'orange')
f.line([(630,195),(700,195)],both=True)
f.box('db',50,616,580,86,'Supabase',['PostgreSQL with pgvector: documents, roles, passages, vectors, settings','Private Storage: original files'],'grey')
f.line([(50,195),(28,195),(28,660),(50,660)],both=True,label=None)
f.line([(145,538),(145,616)],True,both=True)
f.line([(630,351),(642,351),(642,586),(600,586),(600,616)],both=True)
f.box('oth',700,300,170,102,'Two more servers',['same containers,','same database;','no server has a GPU'],'white')
f.line([(785,76),(785,122),(860,122),(860,126)],True) if 0 else None
open('f1.html','w').write(f.html())

# 5.2 ingestion
g=F(880,820)
g.box('up',190,12,500,82,'Upload',['check type, size (50 MiB) and content; choose reader roles;','record SHA-256; keep the original in private Storage'],'white')
g.box('pdf',10,142,560,82,'PDF: background job',['batches of up to 8 pages, saved after each batch;','pages with a text layer and scanned pages go in separate batches'])
g.box('of',600,142,270,82,'Office, text and image files',['one request','to the parser'])
g.line([(290,94),(290,142)]); g.line([(650,94),(650,118),(735,118),(735,142)])
g.box('tl',10,290,250,102,'Page with a text layer',['text taken from the file;','layout: PP-DocLayoutV3;','tables: TableFormer'])
g.box('sc',300,290,280,102,'Scanned page',['same layout and table models;','lines: RapidOCR; text: VietOCR','(or Tesseract, set by the admin)'])
g.box('dc',600,290,270,102,'Docling converter',['text and tables from the file;','OCR for images and for','pictures inside Office files'])
g.line([(135,224),(135,290)],label='at least 200 characters',at=(143,262),anchor='start')
g.line([(440,224),(440,290)],label='little text or a scan',at=(448,262),anchor='start'); g.line([(735,224),(735,290)])
g.box('po',190,446,500,62,'Parser output saved',['elements, tables, page numbers and headings in reading order'],'grey')
for x in (135,735): g.line([(x,392),(x,420),(440,420),(440,446)])
g.line([(440,392),(440,446)])
g.box('st',10,560,270,102,'Structure',['one block per article,','or per page if none;','tables join the text before'],'green')
g.box('wi',305,560,270,102,'Windows',['blocks joined into one text;','512 tokens, moving by 256;','page and heading kept'],'green')
g.box('ve',600,560,270,102,'Embedding',['one vector per window,','from the encoder in use'],'green')
g.line([(440,508),(440,534),(145,534),(145,560)]); g.line([(280,611),(305,611)]); g.line([(575,611),(600,611)])
g.box('ix',190,720,680,82,'Index in Supabase, then mark the document ready',['passage, vector, page, heading and reader roles;','only ready documents can be searched'],'grey')
g.line([(735,662),(735,720)])
g.box('ho',10,720,150,82,'Handoff only',['stop at parsed;','worker chunks'],dash=True); 
g.line([(190,477),(-8,477),(-8,761),(10,761)],True)
open('f2.html','w').write(g.html())

# 5.3 answering
q=F(880,742)
X=[10,232,454,676]; W=194
q.box('a',X[0],12,W,102,'Question',['chat request with','the signed-in role'],'white')
q.box('b',X[1],12,W,102,'Access check',['may ask documents?','roles read on the server'],'white')
q.box('c',X[2],12,W,102,'Rewrite and split',['fix chat spelling; up to','two searches, or none','for small talk'],dash=True)
q.box('d',X[3],12,W,102,'Embed the question',['same encoder as','the stored passages'])
for a in range(3): q.line([(X[a]+W,63),(X[a+1],63)])
q.box('e',X[3],170,W,122,'Vector search',['pgvector, cosine;','ready, active passages','the role may read;','nearest 100'])
q.line([(X[3]+W/2,114),(X[3]+W/2,170)])
q.box('f',X[2],170,W,122,'Keep candidates',['first 30 passages','go to the reranker'])
q.box('g',X[1],170,W,122,'Rerank',['cross-encoder reads','question + passage in','512-token windows;','best window counts'])
q.box('h',X[0],170,W,122,'Select evidence',['top 5 passages','that fit the limit','for the prompt'])
for a in (3,2,1): q.line([(X[a],231),(X[a-1]+W,231)])
q.line([(X[3]+W/2,292),(X[3]+W/2,332),(X[0]+W/2+50,332),(X[0]+W/2+50,292)],True,label='reranker turned off: best 5 search results go straight to the prompt',at=(480,325))
q.box('i',X[0],390,W,102,'Write the answer',['language model sees','only these passages','and must cite them'],'orange')
q.line([(X[0]+W/2,292),(X[0]+W/2,390)])
q.box('j',X[1],390,W,102,'Citation check',['every cited number','must be one of','the passages'],'green')
q.box('k',X[2],390,W,102,'Claim check',['arithmetic, then a model','compares each claim','with its source'],'green',True)
q.box('l',X[3],390,W,102,'Answer with sources',['progress is streamed;','the text is sent','once, at the end'],'white')
for a in range(3): q.line([(X[a]+W,441),(X[a+1],441)])
q.box('m',X[0],560,W,82,'“Not enough',['information in the','documents”'],'grey') if 0 else q.box('m',X[0],560,W,82,'Not covered',['the user is told so','instead of a guess'],'grey')
q.box('n',X[1],560,416,82,'Answer withheld',['no citation, a wrong citation, or a claim the source','does not support; the closest documents are named'],'grey')
q.line([(X[0]+W/2,492),(X[0]+W/2,560)]); q.line([(X[1]+W/2,492),(X[1]+W/2,560)]); q.line([(X[2]+W/2,492),(X[2]+W/2,560)],True)
q.o.append('<g><rect x="10" y="690" width="34" height="20" rx="4" fill="#EAF2FC" stroke="#2F6FBF" stroke-width="1.6"/><text x="52" y="705" class="e">retrieval, studied in RQ1 to RQ3</text><rect x="318" y="690" width="34" height="20" rx="4" fill="#fff" stroke="#8A94A3" stroke-width="1.6" stroke-dasharray="6 4"/><text x="360" y="705" class="e">dashed: optional, off unless the server or an administrator turns it on</text></g>')
q.h=722
open('f3.html','w').write(q.html())

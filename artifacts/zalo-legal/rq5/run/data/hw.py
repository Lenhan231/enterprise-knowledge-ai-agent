"""Speed and hardware use per kind of file: python3 hw.py <dir>"""
import json,re,sys,collections,statistics as S
d=sys.argv[1]; r=[json.loads(l) for l in open(d+'/results.jsonl')]
U={'KiB':1/2**20,'MiB':1/1024,'GiB':1,'B':0}
def gb(s): m=re.match(r'([\d.]+)(\w+)',s); return float(m[1])*U[m[2]]
st=collections.defaultdict(dict)
for l in open(d+'/stats.csv'):
    p=l.strip().split(',')
    if len(p)==4: st[float(p[0])][p[1]]=(float(p[2].strip('%')),gb(p[3].split(' /')[0]))
gp=[[float(v) for v in l.split(',')] for l in open(d+'/gpu.csv')]
def grp(x): return x['kind'] if x['kind']!='text' else ('pdf-text' if x['format']=='pdf' else 'office/txt' if x['format']!='doc' else 'doc')
def rep(name,xs):
    win=[(x['start'],x['start']+x['seconds']+1) for x in xs]; inside=lambda t:any(a<=t<=b for a,b in win)
    rows=[v for t,v in st.items() if inside(t)]; g=[v for v in gp if inside(v[0])]
    if not rows: return
    tot=[sum(c for c,_ in v.values())/12 for v in rows]; mem=[sum(m for _,m in v.values()) for v in rows]
    pg=sum(x.get('page_count') or 0 for x in xs); s=[x['seconds'] for x in xs]
    print(f"{name:11} n={len(xs):3} sec median {S.median(s):6.1f} max {max(s):6.1f} total {sum(s):7.0f} | pages {pg:4} s/page {sum(s)/pg if pg else 0:5.2f} | CPU% of 12 threads mean {S.mean(tot):4.1f} max {max(tot):4.1f} | RAM GB mean {S.mean(mem):4.1f} max {max(mem):4.1f} | GPU% mean {S.mean(v[1] for v in g):4.1f} max {max(v[1] for v in g):3.0f} | VRAM GB max {max(v[2] for v in g)/1024:.1f} | samples {len(rows)}")
g=collections.defaultdict(list); [g[grp(x)].append(x) for x in r if x.get('processing_status')=='ready']
for k,v in g.items(): rep(k,v)
rep('ALL',r)

"""question -> chunk lookup for reviewers. Writes run/qc.json; prints the quotes that are not word-for-word in a chunk."""
import csv,json,re,unicodedata,difflib,collections
W=lambda s:[(m.group().lower(),m.start(),m.end()) for m in re.finditer(r'\w+',unicodedata.normalize('NFC',s))]
C=collections.defaultdict(list)
for l in open('chunks-512-256-fixed-ocr.jsonl'):
    k=json.loads(l); k['text']=unicodedata.normalize('NFC',k['text']); k['w']=W(k['text']); C[k['doc_id']].append(k)
out=[]
for r in csv.DictReader(open('questions.csv')):
    qs=[q.strip() for q in r['evidence_quote'].split(' || ')] if r['evidence_quote'].strip() else ['']; ds=re.findall(r'D\d+',r['doc_ids'])
    if len(ds) not in (0,1,len(qs)): print('ALIGN?',r['question_id'],ds,len(qs))
    for i,q in enumerate(qs):
        row={**r,'quote':q,'part':i+1,'doc':(ds[i] if len(ds)>1 else ds[0]) if ds else '','chunks':[],'match':None,'text':''}
        if q:
            w=[x[0] for x in W(q)]; n=len(w); best=[]
            for k in C[row['doc']]:
                t=[x[0] for x in k['w']]; pos=next((j for j in range(len(t)-n+1) if t[j]==w[0] and t[j:j+n]==w),None)
                if pos is not None: best.append((1.0,k,pos,pos+n)); continue
                b=[b for b in difflib.SequenceMatcher(None,w,t,autojunk=False).get_matching_blocks() if b.size]
                if b: big=max(b,key=lambda x:x.size); best.append((sum(x.size for x in b)/n*0.999,k,max(0,big.b-big.a),min(len(t),big.b-big.a+n)))
            m=max(x[0] for x in best); top=[x for x in best if x[0]>=(1 if m==1 else m-1e-9)]; _,k,a,e=top[0]
            row['match']=m; row['chunks']=[x[1]['chunk_id'] for x in top]
            row['a'],row['e']=k['w'][a][1],k['w'][min(e,len(k['w']))-1][2]
            a,e=max(0,a-12),min(len(k['w'])-1,e+12); row['text']=re.sub(r'\s+',' ',k['text'][k['w'][a][1]:k['w'][e][2]])
        out.append(row)
json.dump(out,open('run/qc.json','w'),ensure_ascii=False)
x=[o for o in out if o['quote']]; print(len(out),'rows',len({o['question_id'] for o in out}),'questions; quotes',len(x),'exact',sum(o['match']==1 for o in x))
for o in x:
    if o['match']<1: print(f"\n{o['question_id']} {o['part']} {o['type']} {o['match']:.2f} {o['chunks'][:3]}\n  Q: {o['quote'][:230]}\n  C: {o['text'][:420]}")

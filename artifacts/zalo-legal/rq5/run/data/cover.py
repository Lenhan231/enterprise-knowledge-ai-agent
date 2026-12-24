"""Does the stored text still hold the words of the original file? Independent extraction, by format."""
import json,re,zipfile,collections,fitz,html,subprocess
def words(s): return re.findall(r'\w+',s.lower())
def xml(p,pat):
    z=zipfile.ZipFile(p); out=[]
    for n in sorted(z.namelist()):
        if re.search(pat,n):
            t=z.read(n).decode('utf8','ignore'); t=re.sub(r'</(w:p|a:p|si|c|row)>|<w:tab/>|<w:br/>','\n',t); out.append(html.unescape(re.sub(r'<[^>]+>','',t)))
    return '\n'.join(out)
for l in open('/rq5/texts.jsonl'):
    d=json.loads(l); p='/rq5/files/'+d['file']; f=d['format']
    if d['kind']!='text' or f=='doc': continue
    s=(xml(p,r'word/document\.xml') if f=='docx' else xml(p,r'ppt/slides/slide\d+\.xml$') if f=='pptx' else xml(p,r'xl/(sharedStrings|worksheets/.*)\.xml$') if f=='xlsx'
       else '\n'.join(x.get_text() for x in fitz.open(p)) if f=='pdf' else open(p,encoding='utf-8-sig').read())
    a,b=collections.Counter(words(s)),collections.Counter(words(d['text']))
    lost=a-b; extra=b-a; n=sum(a.values())
    print(json.dumps({'doc_id':d['doc_id'],'format':f,'src':n,'kept':round(1-sum(lost.values())/n,4),'extra':round(sum(extra.values())/n,4),'lost_top':lost.most_common(6),'extra_top':extra.most_common(5)},ensure_ascii=False))

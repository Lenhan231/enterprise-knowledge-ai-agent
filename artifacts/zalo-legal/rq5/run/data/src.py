"""Text of the original files by page/slide, extracted without the product's parser. One JSON line per page."""
import csv,json,re,zipfile,fitz,html
def clean(t): return html.unescape(re.sub(r'<[^>]+>','',re.sub(r'</(w:p|a:p|si|c|row)>|<w:tab/>|<w:br/>|<a:br/>','\n',t)))
for x in csv.DictReader(open('/rq5/documents.csv',encoding='utf-8')):
    p='/rq5/files/'+x['file_name']; f=x['format']; out=[]
    if f=='pdf': out=[(i+1,q.get_text()) for i,q in enumerate(fitz.open(p))]
    elif f in('docx','xlsx','pptx'):
        z=zipfile.ZipFile(p); n=z.namelist()
        if f=='docx': out=[('',clean(z.read('word/document.xml').decode()))]
        elif f=='xlsx': out=[('',clean(z.read(k).decode())) for k in n if re.search(r'xl/(sharedStrings|worksheets/[^/]*)\.xml$',k)]
        else: out=[(int(re.search(r'(\d+)\.xml',k)[1]),clean(z.read(k).decode())) for k in n if re.search(r'ppt/slides/slide\d+\.xml$',k)]
    elif f in('md','txt','csv'): out=[('',open(p,encoding='utf-8-sig').read())]
    for pg,t in out:
        if t.strip(): print(json.dumps({'d':x['doc_id'],'p':pg,'t':re.sub(r'\s+',' ',t)},ensure_ascii=False))

"""Build one self-contained review page from questions.csv, the chunks and the original files."""
import sys,csv,json,re,io,base64,collections,unicodedata,fitz
from PIL import Image,ImageOps
N=lambda s:unicodedata.normalize('NFC',s)
R=json.load(open('run/qc.json')); OLD={r['question_id']:r for r in csv.DictReader(open('questions.v1.csv'))}; DIFF='--changed' in sys.argv; R=[o for o in R if not DIFF or any(o[k]!=OLD[o['question_id']][k] for k in('question','reference_answer','evidence_quote'))]; D={d['doc_id']:d for d in csv.DictReader(open('documents.csv'))}; C=collections.OrderedDict((k['chunk_id'],k) for k in map(json.loads,open('chunks-512-256-fixed-ocr.jsonl')))
cols=list(csv.DictReader(open('questions.csv')).fieldnames)
fix={('Q070',1):(['D071-042','D071-043'],'* Đăng kỷ thường trú vào chỗ ở hợp pháp thuộc','THIẾU: hệ thống đọc mất dòng "Giấy tờ, tài liệu chứng minh việc sở hữu chỗ ở hợp pháp". Chunk chỉ có nửa đáp án.'),
 ('Q072',1):(['D069-003','D069-004'],'Phòng Cảnh sát giao thông, Công an tỉnh','OCR mất vài chữ, chunk vẫn đủ ý.'),('Q072',2):(['D070-001','D070-002'],'- Công an cấp xã tổ chức','OCR mất cuối câu, chunk vẫn đủ ý.')}
images={}
def image(doc,page):
    d=D[doc]; p='files/'+d['file_name']; key=f'{doc}-{page}'
    if key in images: return key
    if d['format']=='pdf':
        if not page.isdigit(): return None
        x=fitz.open(p)[int(page)-1].get_pixmap(dpi=110); im=Image.frombytes('RGB',(x.width,x.height),x.samples)
    elif d['format'] in('png','jpg','jpeg'): im=ImageOps.exif_transpose(Image.open(p)).convert('RGB')
    else: return None
    im.thumbnail((950,1400)); b=io.BytesIO(); im.convert('L').save(b,'JPEG',quality=55,optimize=True); images[key]='data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode(); return key
Q=collections.OrderedDict()
for o in R:
    q=Q.setdefault(o['question_id'],{'id':o['question_id'],'type':o['type'],'role':o['asker_role'],'q':o['question'],'a':o['reference_answer'],'raw':{k:o[k] for k in cols},'parts':[],**({'oldq':OLD[o['question_id']]['question'],'olda':OLD[o['question_id']]['reference_answer']} if DIFF else {})})
    if not o['quote']: continue
    key=(o['question_id'],o['part']); note=''; ids=o['chunks']; pg=[x.strip() for x in o['pages'].split('||')]; page=pg[o['part']-1] if len(pg)>=o['part'] else ''
    if key in fix:
        ids,s,note=fix[key]; t=N(C[ids[0]]['text']); a=t.index(s); e=a+len(s)
    else:
        t=N(C[ids[0]]['text']); a,e=o['a'],o['e']
        if o['match']<1: note='Hệ thống viết lại bảng theo dạng khác.' if o['doc'] in('D082','D083','D084') else 'Chunk sai vài chữ hoặc dấu do OCR.' if D[o['doc']]['kind']!='text' else 'Trích đoạn dài hơn phần có trong một chunk, hoặc khác cách trình bày. So với file gốc.'
    d=D[o['doc']]; q['parts'].append({'quote':o['quote'],'doc':o['doc'],'file':d['file_name'],'page':page,'url':d['source_url'] if d['source_url'].startswith('https://') else '','ids':ids,'chunk':t,'a':a,'e':e,'note':note,'img':image(o['doc'],page)})
docs=collections.OrderedDict()
for k in C.values():
    t=N(k['text']); x=docs.setdefault(k['doc_id'],{'id':k['doc_id'],'file':k['file_name'],'text':''}); s=x['text']
    n=next((n for n in range(min(len(s),len(t)),0,-1) if s.endswith(t[:n])),0); x['text']=s+('' if n or not s else '\n')+t[n:]
data=json.dumps({'cols':cols,'questions':list(Q.values()),'docs':list(docs.values()),'images':images},ensure_ascii=False).replace('</','<\\/')
h=open('run/review/template.html',encoding='utf-8').read()
if DIFF: h=h.replace('rq5-review-1','rq5-review-2').replace('questions-duyet-','questions-duyet-lan2-').replace('Duyệt 100 câu hỏi RQ5','Duyệt lại câu đã sửa RQ5').replace('<h1>Duyệt câu hỏi RQ5','<h1>Duyệt lại câu đã sửa')
open('duyet-lai-cau-da-sua.html' if DIFF else 'duyet-cau-hoi.html','w',encoding='utf-8').write(h.replace('__DATA__',data))
print(len(Q),'questions',sum(len(q['parts']) for q in Q.values()),'parts',len(images),'images',len(docs),'docs',sum(bool(p['note']) for q in Q.values() for p in q['parts']),'notes')

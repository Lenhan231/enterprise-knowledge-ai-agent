#!/usr/bin/env python3
"""RQ5: an offline page for labelling, and the step that puts the three raters' files back into labels.csv.

  python label_page.py page  --questions questions.csv --labels labels.csv --styles question_styles.csv --out cham-nhan.html
  python label_page.py merge --labels labels.csv --raters Huy.csv An.csv Nhan.csv   (in the order rater_1, rater_2, rater_3)

Round 1 is the 30 shared questions; round 2 gives every rater a third of the others and opens on the page by choice,
after kappa on round 1 is at least 0.6. Neither the page nor the files say which run found a passage.
"""
import argparse
import csv
import json
from pathlib import Path

from pool import shared_questions

RATERS = ["Huy", "An", "Nhân"]
PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Chấm đoạn văn RQ5</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.55 system-ui,"Segoe UI",sans-serif;color:#1c2321;background:#f3f4f2}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #d5dad7;padding:10px 20px;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
h1{font-size:17px;margin:0}main{max-width:900px;margin:0 auto;padding:20px 20px 110px}select,button{font:inherit;padding:7px 14px;border:1px solid #b9c1bd;border-radius:6px;background:#fff;color:inherit;cursor:pointer}
button:focus-visible,select:focus-visible{outline:3px solid #2b7a5b}h2{font-size:20px;margin:4px 0 8px;text-wrap:balance}.a{color:#4a5651;margin:0 0 16px}
#t{background:#fff;border:1px solid #d5dad7;border-radius:6px;padding:16px;white-space:pre-wrap;overflow-wrap:anywhere}#f{font-weight:600;margin:0 0 6px}.row{border-left:4px solid #b9c1bd;padding:4px 0 4px 12px;margin:8px 0}.row i{font-style:normal;font-size:14px;color:#66716c}.row span+span:before{content:" · ";color:#66716c}.tip{background:#e6efe9;border-radius:6px;padding:8px 12px;margin:0 0 12px}
mark{color:inherit;border-radius:3px;padding:1px 2px}mark.a1{background:#ffd95e;font-weight:600}mark.q1{background:#cfe8dc}#k{font-size:14px;color:#4a5651;margin:0 0 10px}
footer{position:fixed;inset:auto 0 0;background:#fff;border-top:1px solid #d5dad7;padding:12px;display:flex;gap:10px;justify-content:center;flex-wrap:wrap}
button[aria-pressed=true]{background:#1f5c44;color:#fff;border-color:#1f5c44}#p{font-variant-numeric:tabular-nums}#save{margin-left:auto}
</style><header><h1>Chấm đoạn văn RQ5</h1><label>Người chấm <select id="w"><option value="">Chọn tên</option></select></label>
<label>Đợt <select id="r"><option value="1">1: 30 câu chung</option><option value="2">2: phần của tôi</option></select></label><span id="p" aria-live="polite"></span><button id="save">Tải kết quả (CSV)</button></header>
<main><p id="m"></p><h2 id="q"></h2><p class="a" id="o"></p><p class="a" id="a"></p><p class="tip" id="tip">Không cần đọc hết. Chỉ tìm xem đoạn có thông tin như trong <b>đáp án</b> không: có, dù chỉ một phần, bấm <b>1</b>; không có, bấm <b>0</b>.</p><p id="k"><label><input type="checkbox" id="h" checked> Tô màu</label> <label><input type="checkbox" id="z"> Chữ gốc</label> &nbsp;<mark class="a1">trùng chữ với đáp án</mark> <mark class="q1">trùng chữ với câu hỏi</mark>. Màu chỉ giúp tìm chữ nhanh, không có nghĩa là đoạn đúng.</p><p id="f"></p><div id="t"></div></main>
<footer><button id="b">← Trước</button><button id="y" aria-pressed="false">Có thông tin cần (1)</button><button id="n" aria-pressed="false">Không giúp (0)</button><button id="x">Sau →</button><button id="u">Đoạn chưa chấm</button></footer>
<script>
const D=__DATA__,K="rq5-label-__KEY__",$=i=>document.getElementById(i);let S={};try{S=JSON.parse(localStorage.getItem(K))||{}}catch{}
const fold=s=>s.normalize("NFD").replace(/[\\u0300-\\u036f]/g,"").replace(/[đĐ]/g,"d").toLowerCase().replace(/^0+(?=\\d)/,""),words=s=>[...s.matchAll(/[\\p{L}\\p{N}]+/gu)].map(m=>({w:fold(m[0]),a:m.index,e:m.index+m[0].length}));
const STOP=new Set("la co cua va cho cac nhung duoc trong khi thi ma o de tu den voi nay do mot bi phai hay hoac neu ai gi nao bao nhieu may lau the khong ko theo ve tai ra vao con minh toi ban no cung da se roi sau truoc tren duoi moi chi nhu bang qua lam sao xong chua a z v j dc thanh chung nhanh trung".split(" "));
// Same rule for every passage: two neighbouring words shared with the answer or question, a number of the answer, or one long word.
function terms(s,digits){const w=words(s).map(x=>x.w),two=new Set,one=new Set;w.forEach((x,k)=>{if(k&&!(STOP.has(x)&&STOP.has(w[k-1])))two.add(w[k-1]+" "+x);if((/\\d/.test(x)&&x.length>=digits)||(x.length>=5&&!STOP.has(x)&&!/^(ng|nh|th|tr|ch|ph|kh|gi|qu)/.test(x)))one.add(x)});return{two,one}}
function paint(box,text,q){if(!$("h").checked){box.append(text);return}const w=words(text),c=w.map(()=>"");
for(const[t,cls]of[[terms(q.s||q.q,2),"q1"],[terms(q.a,1),"a1"]])w.forEach((x,k)=>{if(t.one.has(x.w))c[k]=cls;if(k&&t.two.has(w[k-1].w+" "+x.w)&&!/\\n/.test(text.slice(w[k-1].e,x.a)))c[k]=c[k-1]=cls});
let at=0;for(let k=0;k<w.length;k++){if(!c[k])continue;let z=k;while(z+1<w.length&&c[z+1]===c[k]&&!/\\n/.test(text.slice(w[z].e,w[z+1].a)))z++;box.append(text.slice(at,w[k].a));const m=document.createElement("mark");m.className=c[k];m.textContent=text.slice(w[k].a,w[z].e);box.append(m);at=w[z].e;k=z}box.append(text.slice(at))}
// Tables were stored as "Columns: a | b | Row 1: a: x | b: y": show one block per row, without the labels that say nothing.
function layout(text,q){const box=$("t");box.textContent="";if($("z").checked){paint(box,text,q);return}
const parts=text.split(" | "),names=new Set;let on=false;for(const p of parts){const c=/^Columns: (.*)/.exec(p);if(c)on=true;else if(/^Row \\d+:/.test(p))on=false;if(on)names.add((c?c[1]:p).trim())}
const cell=p=>{const m=/^(column_\\d+):\\s*(.*)$/s.exec(p);if(m)return["",m[2]];for(let k=p.indexOf(":");k>=0;k=p.indexOf(":",k+1))if(names.has(p.slice(0,k).trim()))return[p.slice(0,k).trim(),p.slice(k+1).trim()];return null};
let row=null,cols=null;const shut=()=>{if(cols&&cols.length){const d=document.createElement("div");d.className="row";paint(d,"Tên cột: "+cols.join(", "),q);box.append(d)}cols=null};
for(let p of parts){const c=/^Columns: (.*)/.exec(p),n=/^Row \\d+:\\s*(.*)$/s.exec(p);if(c){row=null;shut();cols=[c[1]];continue}if(cols&&!n){cols.push(p);continue}
if(n){cols=null;row=null;p=n[1]}const v=cell(p);if(v){if(!row){row=document.createElement("div");row.className="row";box.append(row)}if(v[1]){const e=document.createElement("span");if(v[0]&&!/^column_/.test(v[0])){const l=document.createElement("i");l.textContent=v[0]+": ";e.append(l)}paint(e,v[1],q);row.append(e)}continue}
const d=document.createElement("div");paint(d,p,q);(n||!row?box:row).append(d)}
if(cols&&cols.length>1)cols=cols.filter(x=>!/^column_/.test(x));shut();for(const d of box.querySelectorAll(".row"))if(!d.textContent.trim())d.remove()}
let i=0;D.raters.forEach((n,k)=>$("w").add(new Option(n,k)));$("w").value=S.w??"";$("r").value=S.r??"1";
const mine=()=>$("w").value===""?[]:D.pairs.filter(x=>D.q[x[0]].o===($("r").value==="1"?-1:+$("w").value)),L=()=>S["l"+$("w").value]??={};
const id=x=>x[0]+"|"+x[1],keep=()=>{S.w=$("w").value;S.r=$("r").value;try{localStorage.setItem(K,JSON.stringify(S))}catch{alert("Trình duyệt không lưu được. Hãy tải CSV trước khi đóng trang.")}};
function show(){const P=mine(),none=!P.length;for(const e of["b","y","n","x","u","save"])$(e).disabled=none;$("m").textContent=$("w").value===""?"Chọn tên của bạn để bắt đầu. Chấm 1 nếu đoạn chứa ít nhất một phần thông tin cần để trả lời, kể cả khi đoạn không ghi tên cơ quan. Chấm 0 nếu chỉ cùng chủ đề. Không trao đổi với nhau.":"";
if(none){for(const e of["q","o","a","f","t","p"])$(e).textContent="";$("tip").hidden=$("k").hidden=true;return}$("tip").hidden=$("k").hidden=false;i=Math.max(0,Math.min(i,P.length-1));const x=P[i],q=D.q[x[0]],v=L()[id(x)];$("q").textContent=q.s||q.q;$("o").textContent=q.s?"Người dùng gõ: "+q.q:"";$("o").hidden=!q.s;$("a").textContent="Đáp án: "+q.a;const[f,...t]=D.t[x[1]].split("] ");$("f").textContent="File: "+f.slice(1);layout(t.join("] "),q);
$("y").setAttribute("aria-pressed",v==="1");$("n").setAttribute("aria-pressed",v==="0");$("p").textContent=`${x[0]} · đoạn ${i+1}/${P.length} · đã chấm ${P.filter(x=>L()[id(x)]).length}`}
const go=k=>{i=k;show();scrollTo(0,0)},mark=v=>{const P=mine();if(!P.length)return;L()[id(P[i])]=v;keep();i<P.length-1?go(i+1):show()};
$("b").onclick=()=>go(i-1);$("x").onclick=()=>go(i+1);$("y").onclick=()=>mark("1");$("n").onclick=()=>mark("0");$("u").onclick=()=>{const k=mine().findIndex(x=>!L()[id(x)]);k<0?alert("Đã chấm hết đợt này."):go(k)};
$("w").onchange=$("r").onchange=()=>{keep();const k=mine().findIndex(x=>!L()[id(x)]);go(k<0?0:k)};
addEventListener("keydown",e=>{if(/SELECT|INPUT/.test(e.target.tagName)||e.ctrlKey||e.metaKey||e.altKey||e.repeat)return;if(e.key==="1")mark("1");else if(e.key==="0")mark("0");else if(e.key==="ArrowLeft")go(i-1);else if(e.key==="ArrowRight")go(i+1)});
$("h").onchange=$("z").onchange=show;$("save").onclick=()=>{const l=L(),c="question_id,passage_id,label\\n"+D.pairs.filter(x=>l[id(x)]).map(x=>[...x,l[id(x)]].join()).join("\\n")+"\\n",a=document.createElement("a");a.href=URL.createObjectURL(new Blob([c],{type:"text/csv"}));a.download=`nhan-rq5-${D.raters[$("w").value]}.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
const k0=mine().findIndex(x=>!L()[id(x)]);go(k0<0?0:k0)</script></html>"""


def merge(rows, files):
    """Copy each rater's labels into their column; a changed or unknown label stops the merge."""
    index = {(r["question_id"], r["passage_id"]): r for r in rows}
    for column, labels in zip(("rater_1", "rater_2", "rater_3"), files):
        for label in labels:
            row = index.get((label["question_id"], label["passage_id"]))
            if row is None or label["label"] not in ("0", "1") or row[column] not in ("", label["label"]):
                raise SystemExit(f"{column}: unexpected label {label}")
            row[column] = label["label"]
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("page", "merge"))
    ap.add_argument("--questions")
    ap.add_argument("--labels", required=True)
    ap.add_argument("--out")
    ap.add_argument("--styles", help="question_styles.csv: show the standard spelling above the typed question")
    ap.add_argument("--raters", nargs=3)
    args = ap.parse_args()
    read = lambda path: list(csv.DictReader(open(path, encoding="utf-8-sig", newline="")))
    rows = read(args.labels)
    if args.step == "merge":
        merge(rows, [read(path) for path in args.raters])
        with open(args.labels, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
        print({c: sum(bool(r[c]) for r in rows) for c in ("rater_1", "rater_2", "rater_3")}, "of", len(rows))
        return
    asked = [q for q in read(args.questions) if q["type"] not in ("none", "forbidden")]
    shared = set(shared_questions(asked))
    rest = [q["question_id"] for q in asked if q["question_id"] not in shared]
    owner = {**dict.fromkeys(shared, -1), **{q: i % 3 for i, q in enumerate(rest)}}
    plain = {r["question_id"]: r["standard_spelling"] for r in read(args.styles)} if args.styles else {}
    data = {"raters": RATERS, "pairs": [[r["question_id"], r["passage_id"]] for r in rows], "t": {r["passage_id"]: r["passage_text"] for r in rows},
            "q": {q["question_id"]: {"q": q["question"], "a": q["reference_answer"], "s": plain.get(q["question_id"], ""), "o": owner[q["question_id"]]} for q in asked}}
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    Path(args.out).write_text(PAGE.replace("__KEY__", Path(args.labels).stem).replace("__DATA__", text), encoding="utf-8")
    print({name: sum(owner[r["question_id"]] == i for r in rows) for i, name in enumerate(["chung", *RATERS], -1)})


if __name__ == "__main__":
    main()

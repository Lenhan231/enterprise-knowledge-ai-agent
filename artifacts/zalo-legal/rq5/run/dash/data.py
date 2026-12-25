"""Every RQ5 result the dashboard and the README pictures show, from this repo's own files. Usage: data.py  (writes *.json next to itself)"""
import collections, csv, json, os, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; P = HERE.parents[1]; sys.path.insert(0, str(P))
from score import METRICS, bootstrap, clusters, from_evidence, question_metrics
rd = lambda f: list(csv.DictReader(open(P / f, encoding="utf-8-sig")))
E = {"B": ("aiteam", "aiteamrr"), "C": ("aiteam", "mMiniLM RQ3"), "E": ("e5-small RQ2", "aiteamrr"), "D": ("e5-small RQ2", "mMiniLM RQ3"), "S0": ("e5-base gốc", "mMiniLM gốc"), "F": ("aiteam", "không có"), "G": ("e5-small RQ2", "không có")}
V = {"V2": ("voyage-4-large", "rerank-3"), "V1": ("voyage-4-large", "không có")}  # paid API, added after the seven scores were known: exploratory
ZALO = {"B": .887, "C": .857, "F": .854, "D": .854, "G": .787}  # nDCG@10 on the Zalo test set, RQ4
ENC = {"aiteam": "aiteam", "e5-small RQ2": "rq2", "e5-base gốc": "e5base"}  # results/vps/encode
K = {"ndcg@10": "ndcg", "fe@5": "fe", "hit@1": "hit", "recall@30": "recall"}
Q = [q for q in rd("questions.csv") if q["type"] not in ("none", "forbidden")]; ev = json.load(open(P / "evidence.json")); rel = from_evidence(ev)
sty = {r["question_id"]: r["style"] for r in rd("question_styles.csv")}; docs = {d["doc_id"]: d for d in rd("documents.csv")}
scan = {q["question_id"]: any(docs[d]["kind"] != "text" for d in q["doc_ids"].split(";")) for q in Q}
def load(folder, c):
    run = {r["question_id"]: r for r in map(json.loads, open(P / f"results/{folder}/{c}-{'api' if c in V else 'cuda'}.jsonl", encoding="utf-8"))}
    return {q["question_id"]: question_metrics([x for x, _ in run[q["question_id"]]["ranked"]], rel[q["question_id"]], ev[q["question_id"]]) for q in Q}
S = {(c, w): load(f, c) for c in E for w, f in (("off", "home"), ("on", "home-rewrite"))}
S |= {(c, w): load(f, c) for c in V for w, f in (("off", "voyage"), ("on", "voyage-rewrite"))}
meta = lambda f, c, d: json.load(open(P / f"results/{f}/{c}-{d}.meta.json"))
W = json.load(open(P / "results/home-rewrite/rewrite-vs-off.json"))

def diff(a, b, m, qs=Q):  # a and b are keys of S
    d = [S[a][q["question_id"]][m] - S[b][q["question_id"]][m] for q in qs]; lo, hi = bootstrap(d, clusters(qs))
    return {"diff": round(float(np.mean(d)), 6), "lo": lo, "hi": hi, "better": sum(x > 1e-9 for x in d), "worse": sum(x < -1e-9 for x in d)}

rows = []
for c, (emb, rr) in E.items():
    r = {"code": c, "embedding": emb, "reranker": rr, "zalo_ndcg": ZALO.get(c)}
    for g in ("all", "chat", "standard"):
        for m, k in K.items():
            v = W[c][f"{g} {m}"]; r |= {f"{g}_{k}_off": round(v["off"], 6), f"{g}_{k}_on": round(v["on"], 6), f"{g}_{k}_diff": round(v["diff"], 6), f"{g}_{k}_lo": v["ci95"][0], f"{g}_{k}_hi": v["ci95"][1]}
    for name, off, d in (("gpu", "home", "cuda"), ("home", "home", "cpu"), ("vps", "vps", "cpu")):
        a, b = meta(off, c, d)["time"], meta(off + "-rewrite", c, d)["time"]
        r |= {f"{name}_off": round(a["total"]["median_ms"] / 1000, 4), f"{name}_on": round(b["total"]["median_ms"] / 1000, 4), f"{name}_p95": round(a["total"]["p95_ms"] / 1000, 4), f"embed_{name}": a["embed"]["median_ms"]}
    m = meta("home", c, "cuda"); r |= {"vram_mb": m["peak_gpu_mb_query"], "params_m": m["params_m"], "encode_s": m["index"]["encode_s"], "index_mb": m["index"]["index_fp16_mb"], "chunks": m["index"]["chunks"],
                                                "encode_vps_min": round(json.load(open(P / f"results/vps/encode/encode-{ENC[emb]}.json"))["encode_s"] / 60, 2)}
    rows.append(r)

# The paid API runs elsewhere: no GPU or home CPU time, memory or size. Those cells stay empty.
prices, api = json.load(open(P / "results/voyage/tokens.json")), []
usd = lambda m, k: prices[m][k] / 100 * 1000 / 1e6 * prices["price_usd_per_million_24_dec_2026"][m]  # for 1,000 questions
for c, (emb, rr) in V.items():
    a, b = meta("voyage", c, "api"), meta("voyage-rewrite", c, "api"); r = {"code": c, "embedding": emb, "reranker": rr}
    for g, qs in (("all", Q), ("chat", [q for q in Q if sty[q["question_id"]] != "std"]), ("standard", [q for q in Q if sty[q["question_id"]] == "std"])):
        for m, k in K.items():
            d = diff((c, "on"), (c, "off"), m, qs)
            r |= {f"{g}_{k}_{w}": round(float(np.mean([S[c, w][q["question_id"]][m] for q in qs])), 6) for w in ("off", "on")} | {f"{g}_{k}_{n}": d[n] for n in ("diff", "lo", "hi")}
    api.append(r | {"vps_off": round(a["time"]["total"]["median_ms"] / 1000, 4), "vps_on": round(b["time"]["total"]["median_ms"] / 1000, 4), "vps_p95": round(a["time"]["total"]["p95_ms"] / 1000, 4), "embed_vps": a["time"]["embed"]["median_ms"],
                    "index_mb": a["index"]["index_fp16_mb"], "chunks": a["index"]["chunks"], "encode_vps_min": round(a["index"]["encode_s"] / 60, 2),
                    "usd_1000": round(usd("voyage-4-large", "rewritten_questions") + (usd("rerank-3", "typed_100_questions") if c == "V2" else 0), 3)})
rows = [{k: r.get(k) for k in (*rows[0], "usd_1000")} for r in api + rows]

each = [{"id": q["question_id"], "question": q["question"], "style": "chuẩn" if sty[q["question_id"]] == "std" else "teencode", "file": "scan" if scan[q["question_id"]] else "chữ",
         **{f"{c}_{w}": round(S[c, w][q["question_id"]]["ndcg@10"], 4) for c in (*V, *E) for w in ("off", "on")}} for q in Q]

pairs = [{"pair": p.replace(" ", " − ")} | {f"{k}_{n}": v for m, k in K.items() for n, v in diff((p.split()[0], "off"), (p.split()[1], "off"), m).items()}
         for p in ("D S0", "B C", "C D", "E D", "B D", "C F", "B F", "D G", "E G", "F G", "V2 V1", "V2 B", "V2 D", "V1 B", "V1 D")]
of = lambda f: [q["question_id"] for q in Q if f(q["question_id"])]
groups = [{"group": n, "n": len(ids), **{c: round(float(np.mean([S[c, "off"][i]["ndcg@10"] for i in ids])), 4) for c in (*V, *E)}}
          for n, ids in (("Viết chuẩn", of(lambda i: sty[i] == "std")), ("Teencode, sai chính tả", of(lambda i: sty[i] != "std")), ("File có chữ", of(lambda i: not scan[i])), ("Scan, ảnh", of(lambda i: scan[i])))]

name = lambda d: "Scan, ảnh" if d["kind"] != "text" else {"pdf": "PDF có chữ", "docx": "Word", "doc": "Word", "pptx": "PowerPoint", "xlsx": "Excel, CSV", "csv": "Excel, CSV"}.get(d["format"], "TXT, Markdown")
count = collections.Counter(map(name, docs.values()))
files = [{"kind": k, "n": count[k]} for k in ("PDF có chữ", "Scan, ảnh", "Word", "PowerPoint", "Excel, CSV", "TXT, Markdown")]

if __name__ == "__main__":
    assert len(Q) == 85 and sum(count.values()) == 100 and all(abs(np.mean([e[f"{c}_{w}"] for e in each]) - r[f"all_ndcg_{w}"]) < 1e-3 for r in rows for c in [r["code"]] for w in ("off", "on"))
    for f, x in (("rq5", rows), ("cau", each), ("sosanh", pairs), ("nhom", groups), ("file", files)): json.dump({"rows": x}, open(HERE / f"{f}.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(files); print(groups); [print(p["pair"], p["ndcg_diff"], p["ndcg_lo"], p["ndcg_hi"]) for p in pairs]

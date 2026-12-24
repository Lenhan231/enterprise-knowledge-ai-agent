import json, os
D = json.load(open("run/real-rewrite/rewrite-vs-off.json")); K = {"ndcg@10": "ndcg", "fe@5": "fe", "hit@1": "hit", "recall@30": "recall"}
E = {"B": ("aiteam", "aiteamrr"), "C": ("aiteam", "mMiniLM RQ3"), "E": ("e5-small RQ2", "aiteamrr"), "D": ("e5-small RQ2", "mMiniLM RQ3"), "S0": ("e5-base gốc", "mMiniLM gốc"), "F": ("aiteam", "không có"), "G": ("e5-small RQ2", "không có")}
def sec(f, c, d):
    p = f"run/{f}/{c}-{d}.meta.json"; return round(json.load(open(p))["time"]["total"]["median_ms"] / 1000, 3) if os.path.exists(p) else None
rows = []
for c in E:
    r = {"code": c, "embedding": E[c][0], "reranker": E[c][1]}
    for g in ("all", "chat", "standard"):
        for m, k in K.items():
            v = D[c][f"{g} {m}"]; r |= {f"{g}_{k}_off": round(v["off"], 6), f"{g}_{k}_on": round(v["on"], 6), f"{g}_{k}_diff": round(v["diff"], 6), f"{g}_{k}_lo": v["ci95"][0], f"{g}_{k}_hi": v["ci95"][1]}
    r |= {"gpu_off": sec("real", c, "cuda"), "gpu_on": sec("real-rewrite", c, "cuda"), "home_off": sec("real", c, "cpu"), "home_on": sec("real-rewrite", c, "cpu"), "vps_off": sec("vps/out-off", c, "cpu"), "vps_on": sec("vps/out-on", c, "cpu"),
          "vram_mb": json.load(open(f"run/real/{c}-cuda.meta.json"))["peak_gpu_mb_query"]}
    rows.append(r)
json.dump({"rows": rows}, open("run/dash/rq5.json", "w"), ensure_ascii=False)
for r in rows: print({k: r[k] for k in ("code", "all_ndcg_off", "all_ndcg_on", "gpu_on", "home_on", "vps_off", "vps_on", "vram_mb")})
E = [r[k] for r in rows for k in r if k.endswith(("_lo", "_hi"))]; V = [r[k] for r in rows for k in r if k.startswith(("all", "chat", "stand")) and k.endswith(("off", "on"))]; print(min(E), max(E), min(V), max(V))

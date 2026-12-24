"""RQ5 part 2: rewrite on minus off, per configuration. compare_rewrite.py [folder with the rewritten runs]"""
import csv, json, os, sys
import numpy as np
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"; sys.path.insert(0, P)
from score import METRICS, bootstrap, clusters, from_evidence, question_metrics
rd = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig")))
folder = sys.argv[1] if len(sys.argv) > 1 else "run/real-rewrite"
Q = [q for q in rd(P + "questions.csv") if q["type"] not in ("none", "forbidden")]; ev = json.load(open(P + "evidence.json")); rel = from_evidence(ev)
sty = {r["question_id"]: r["style"] for r in rd(P + "question_styles.csv")}
load = lambda f, c: {r["question_id"]: r for r in map(json.loads, open(f"{f}/{c}-cuda.jsonl", encoding="utf-8"))}
groups = {"all": Q, "chat": [q for q in Q if sty[q["question_id"]] != "std"], "standard": [q for q in Q if sty[q["question_id"]] == "std"]}
out = {}
for c in ("B", "C", "E", "D", "S0", "F", "G"):
    off, on = load("run/real", c), load(folder, c); out[c] = {}
    score = lambda run, q: question_metrics([x for x, _ in run[q["question_id"]]["ranked"]], rel[q["question_id"]], ev[q["question_id"]])
    for name, qs in groups.items():
        a, b, g = [score(off, q) for q in qs], [score(on, q) for q in qs], clusters(qs)
        for m in METRICS:
            d = [y[m] - x[m] for x, y in zip(a, b)]
            out[c][f"{name} {m}"] = {"off": float(np.mean([x[m] for x in a])), "on": float(np.mean([y[m] for y in b])), "diff": float(np.mean(d)), "ci95": bootstrap(d, g),
                                    "better": sum(z > 1e-9 for z in d), "worse": sum(z < -1e-9 for z in d)}
    out[c]["ms"] = [json.load(open(f"{f}/{c}-cuda.meta.json"))["time"]["total"] for f in ("run/real", folder)]
    for name in groups:
        r = out[c][f"{name} ndcg@10"]; print(f"{c:3}{name:9} nDCG {r['off']:.3f} -> {r['on']:.3f}  {r['diff']:+.3f} {r['ci95']}  better {r['better']} worse {r['worse']}", "| " + " ".join(f"{m} {out[c][f'{name} {m}']['off']:.3f}->{out[c][f'{name} {m}']['on']:.3f}" for m in METRICS[1:]))
json.dump(out, open(f"{folder}/rewrite-vs-off.json", "w"), indent=1)

#!/usr/bin/env python3
"""RQ2 one-time TEST run (README "Dự đoán (ghi trước khi mở test)", locked 2026-12-14 00:40). Runs exactly the locked
rows on the 788 test questions and the locked comparison families; nothing here is used to choose anything.

  run     (Kaggle, one GPU): aiteam base + FT s42/43/44, bgem3 base + FT s42/43/44 (dense, 512, top 100), C (aiteam base,
          questions CPU int8 dynamic, corpus vectors of the GPU FP16 base), then families 1-4; last the descriptive F rows
          (aiteam maxp512, full2048) vs aiteam base.
  compare (any machine): the comparisons listed in a pairs JSON (used by the G Colab driver for families 5-6).
  merge   : several test_report.json -> one report with Holm per seed over all families (1-6).

  python final_test.py run --final-test --test-root /tmp/zalo-test --split split.json --models-root /kaggle/input --out out/
  python final_test.py compare --dataset-root /tmp/zalo-test --pairs pairs.json --out out/
  python final_test.py merge --inputs kaggle/test_report.json g/test_report.json --out merged/

Every comparison: eval/score.py --reference, raw and --collapse-duplicates. Main: nDCG@10 difference, CI95, sign-flip p;
Holm on that p within each seed (one family per seed; seedless rows form their own family; F is descriptive, no Holm).
TOST +-0.03 = CI90 inside (-0.03, +0.03); non-inferiority = CI90 lower bound > -0.03 (rq3 notebook rule). "All seeds"
verdicts as locked. Secondary: exact McNemar on full_evidence@5 and hit@1 (from score.py).
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np
from evaluate import score, score_ordered, write_run

EXPECTED_N, MARGIN, SEEDS = 788, 0.03, (42, 43, 44)
FT_LR = {"aiteam": 1e-5, "bgem3": 2e-5}  # locked cells, skip-top 0 (README "Dự đoán (ghi trước khi mở test)")
TOST, NONINF = {"1", "4", "5"}, {"5"}  # families with a locked equivalence / non-inferiority test
DESCRIPTIVE = {"F"}
RQ3_AITEAM = {"ndcg@10": 0.8320, "full_evidence_questions": 715}  # aiteam top-100 on test, rq3 kernel (T4): cross-check only
VERSIONS = ("raw", "collapsed")


def open_test(root: Path, split: Path, final_test: bool) -> dict:
    """The only door to the test set: needs --final-test, all 788 questions, none of them a train or dev question."""
    assert final_test, "test stays closed (pass --final-test only for the one locked test run)"
    data = C.load(root)
    qids = {q["query_id"] for q in data["queries"]}
    s = json.loads(Path(split).read_text(encoding="utf-8"))
    assert not qids & (set(s["train"]) | set(s["dev"])), "test questions overlap the train/dev split"
    assert len(qids) == EXPECTED_N, (len(qids), "test questions, expected", EXPECTED_N)
    return data


def find_model(root: Path, code: str, seed: int) -> Path:
    """<root>/**/rq2/<code>-lr<lr>-skip0-s<seed>/model (pipeline.py naming), checked against its run_config.json."""
    name = f"{code}-lr{FT_LR[code]:g}-skip0-s{seed}"
    hits = sorted(glob.glob(f"{root}/**/rq2/{name}/model/config.json", recursive=True))
    assert len(hits) == 1, (name, "fine-tuned model not found exactly once under", str(root), hits)
    model = Path(hits[0]).parent
    rc = json.loads((model.parent / "run_config.json").read_text(encoding="utf-8"))
    assert (rc["model"], rc["seed"], rc["skip_top"], rc["smoke"]) == (code, seed, 0, False) and abs(rc["lr"] - FT_LR[code]) < 1e-12, rc
    return model


def rank(dv, qv, starts, doc_ids, qids, path: Path):
    """MaxP article scores (one vector per article when starts = arange) -> top-100 run file, RQ1 tie order."""
    ranked, sc = {}, {}
    for i in range(0, len(qids), 128):
        for q, a in zip(qids[i: i + 128], np.maximum.reduceat(qv[i: i + 128] @ dv.T, starts, axis=1)):
            ranked[q] = score_ordered(doc_ids, a, sc.setdefault(q, {}))[:100]
    write_run(path, ranked, sc)
    return path


def compare(root: Path, run: Path, ref: Path, stem: Path) -> dict:
    return {v: score(root, run, ref, stem.with_name(f"{stem.name}_{v}.json"), v == "collapsed") for v in VERSIONS}


def row(family, seed, a, b, res) -> dict:
    r = {"family": family, "seed": seed, "a": a, "b": b}
    for v, s in res.items():
        d = s["ndcg10_diff_vs_reference"]
        r[v] = {"a_ndcg@10": s["run"]["ndcg@10"], "b_ndcg@10": s["reference"]["ndcg@10"], "diff": d["mean"],
                "ci95": d["ci95"], "ci90": d["ci90"], "p": d["p_permutation"], "p_holm": None,
                "equivalent": -MARGIN < d["ci90"][0] and d["ci90"][1] < MARGIN, "noninferior": d["ci90"][0] > -MARGIN,
                "fe5_mcnemar": s["mcnemar_vs_reference"], "hit1_mcnemar": s["mcnemar_hit1_vs_reference"]}
    return r


def holm(rows: list[dict]) -> None:
    """Holm on the nDCG@10 permutation p, one family per seed (seed None = its own family); F rows are not tested."""
    for v in VERSIONS:
        groups = {}
        for r in rows:
            if r["family"] not in DESCRIPTIVE:
                groups.setdefault(r["seed"], []).append(r[v])
        for g in groups.values():
            adj = 0.0
            for i, x in enumerate(sorted(g, key=lambda x: x["p"])):
                adj = max(adj, min(1.0, (len(g) - i) * x["p"]))
                x["p_holm"] = adj


def verdicts(rows: list[dict]) -> dict:
    """Per family and version: better / worse (CI95 excludes 0 and Holm p < 0.05) at every seed; equivalence and
    non-inferiority only for the families where they were locked, again at every seed."""
    out = {}
    for fam in sorted({r["family"] for r in rows} - DESCRIPTIVE):
        for v in VERSIONS:
            xs = [r[v] for r in rows if r["family"] == fam]
            o = out.setdefault(fam, {})[v] = {
                "n": len(xs), "better_all": all(x["ci95"][0] > 0 and x["p_holm"] < 0.05 for x in xs),
                "worse_all": all(x["ci95"][1] < 0 and x["p_holm"] < 0.05 for x in xs)}
            if fam in TOST:
                o["equivalent_all"] = all(x["equivalent"] for x in xs)
            if fam in NONINF:
                o["noninferior_all"] = all(x["noninferior"] for x in xs)
    return out


def run_metrics(root: Path, runs: dict, out: Path) -> dict:
    keys = ("ndcg@10", "full_evidence_questions", "full_evidence@5", "hit@1", "recall@5", "mrr@10", "recall@30", "recall@100")
    return {tag: {v: {k: score(root, p, None, out / f"{tag}_{v}.json", v == "collapsed")["run"][k] for k in keys}
                  for v in VERSIONS} for tag, p in runs.items()}


def f3(x):
    return f"{x:+.4f}" if x is not None else "–"


def markdown(rep: dict) -> str:
    L = ["# RQ2 test (788 câu, mở một lần)", "", "## Từng dòng", "",
         "| Dòng | nDCG@10 | FE@5 | hit@1 | recall@30 | recall@100 | nDCG@10 gộp trùng |", "|---|---:|---:|---:|---:|---:|---:|"]
    for tag, m in rep["runs"].items():
        r = m["raw"]
        L.append(f"| {tag} | {r['ndcg@10']:.4f} | {r['full_evidence_questions']} | {r['hit@1']:.4f} | {r['recall@30']:.4f} | "
                 f"{r['recall@100']:.4f} | {m['collapsed']['ndcg@10']:.4f} |")
    for v in VERSIONS:
        L += ["", f"## So sánh ({'bản thường' if v == 'raw' else 'gộp trùng'}; Holm theo seed, F chỉ mô tả)", "",
              "| Họ | Seed | A | B | nDCG@10 A | B | Hiệu | CI95 | CI90 | p | p Holm | TOST ±0,03 | không kém | FE@5 A/B (p) | hit@1 A/B (p) |",
              "|---|---|---|---|---:|---:|---:|---|---|---:|---:|---|---|---|---|"]
        for r in rep["rows"]:
            x, fe, h = r[v], r[v]["fe5_mcnemar"], r[v]["hit1_mcnemar"]
            L.append(f"| {r['family']} | {r['seed'] or '–'} | {r['a']} | {r['b']} | {x['a_ndcg@10']:.4f} | {x['b_ndcg@10']:.4f} | "
                     f"{x['diff']:+.4f} | [{x['ci95'][0]:+.3f}; {x['ci95'][1]:+.3f}] | [{x['ci90'][0]:+.3f}; {x['ci90'][1]:+.3f}] | "
                     f"{x['p']:.3g} | {'–' if x['p_holm'] is None else format(x['p_holm'], '.3g')} | "
                     f"{'có' if x['equivalent'] else 'không'} | {'có' if x['noninferior'] else 'không'} | "
                     f"{fe['run_only']}/{fe['reference_only']} ({fe['p_exact']:.2g}) | {h['run_only']}/{h['reference_only']} ({h['p_exact']:.2g}) |")
    L += ["", "## Kết luận theo họ (đủ mọi seed)", "", "```", json.dumps(rep["verdicts"], indent=1, ensure_ascii=False), "```"]
    if rep.get("extra"):
        L += ["", "## Ghi chú", "", "```", json.dumps(rep["extra"], indent=1, ensure_ascii=False), "```"]
    return "\n".join(L) + "\n"


def write_report(rows: list[dict], runs: dict, out: Path, extra: dict | None = None) -> dict:
    holm(rows)
    rep = {"rows": rows, "verdicts": verdicts(rows), "runs": runs, "extra": extra or {}}
    C.write_json(out / "test_report.json", rep)
    (out / "test_report.md").write_text(markdown(rep), encoding="utf-8")
    return rep


def compare_all(root: Path, pairs: list[dict], out: Path) -> list[dict]:
    """pairs: {family, seed, a, a_run, b, b_run} -> report rows (scores kept under out/scores/)."""
    (out / "scores").mkdir(parents=True, exist_ok=True)
    rows = []
    for p in pairs:
        stem = out / "scores" / f"f{p['family']}_s{p['seed']}_{p['a']}_vs_{p['b']}".replace(" ", "_")
        rows.append(row(p["family"], p["seed"], p["a"], p["b"], compare(root, Path(p["a_run"]), Path(p["b_run"]), stem)))
        x = rows[-1]["raw"]
        print("CMP", p["family"], p["seed"], p["a"], "vs", p["b"], "%+.4f ci90 %s p %.3g" % (x["diff"], x["ci90"], x["p"]), flush=True)
    return rows


def run(a):
    import torch
    data = open_test(a.test_root, a.split, a.final_test)
    docs, doc_ids = data["docs"], [d["_id"] for d in data["docs"]]
    qids, qtexts = [q["query_id"] for q in data["queries"]], [q["text"] for q in data["queries"]]
    models = {(code, s): find_model(a.models_root, code, s) for code in FT_LR for s in SEEDS}  # fail before any GPU work
    rd = a.out / "runs"
    rd.mkdir(parents=True, exist_ok=True)
    one = np.arange(len(docs))
    runs, info, t0 = {}, {"gpu": torch.cuda.get_device_name(), "torch": torch.__version__, "n": len(qids),
                          "dataset_sha256": data["file_hashes"], "models": {f"{c}_s{s}": str(p) for (c, s), p in models.items()},
                          "corpus_encode_seconds": {}, "peak_gpu_mb": {}}, perf_counter()

    def dense(tag, model, cfg):
        torch.cuda.reset_peak_memory_stats()
        t = perf_counter()
        dv = C.encode(model, [d["text"] for d in docs], cfg["dp"])
        info["corpus_encode_seconds"][tag] = round(perf_counter() - t, 1)
        qv = C.encode(model, qtexts, cfg["qp"])
        runs[tag] = rank(dv, qv, one, doc_ids, qids, rd / f"{tag}.jsonl")
        info["peak_gpu_mb"][tag] = C.peak_mb()
        print(f"[{perf_counter() - t0:.0f}s]", tag, "done", flush=True)
        return dv, qv

    keep = {}
    for code in FT_LR:
        cfg = C.MODELS[code]
        for s in (None, *SEEDS):
            tag = f"{code}_base" if s is None else f"{code}_ft_s{s}"
            m = C.load_model(cfg, "cuda", None if s is None else str(models[code, s]))
            dv, qv = dense(tag, m, cfg)
            if tag == "aiteam_base":
                keep = {"model": m, "qv": qv}
                # C: only the question side changes (CPU int8 dynamic, as speed_c.py); corpus = these GPU FP16 vectors
                cpu = C.load_model(cfg, "cpu")
                int8 = torch.ao.quantization.quantize_dynamic(copy.deepcopy(cpu), {torch.nn.Linear}, dtype=torch.qint8)
                runs["c_int8"] = rank(dv, C.encode(int8, qtexts, cfg["qp"]), one, doc_ids, qids, rd / "c_int8.jsonl")
                info["c_torch_threads"] = torch.get_num_threads()
                del cpu, int8
            else:
                del m
            torch.cuda.empty_cache()

    pairs = [{"family": f, "seed": s, "a": a_, "a_run": runs[a_], "b": b_, "b_run": runs[b_]}
             for s in SEEDS for f, a_, b_ in (("1", f"aiteam_ft_s{s}", "aiteam_base"), ("2", f"bgem3_ft_s{s}", "bgem3_base"),
                                              ("3", f"bgem3_ft_s{s}", "aiteam_base"))]
    pairs.append({"family": "4", "seed": None, "a": "c_int8", "a_run": runs["c_int8"], "b": "aiteam_base", "b_run": runs["aiteam_base"]})
    rows = compare_all(a.test_root, pairs, a.out)
    metrics = run_metrics(a.test_root, runs, a.out / "scores")
    info["aiteam_base_vs_rq3_test_pools"] = {k: [metrics["aiteam_base"]["raw"][k], v] for k, v in RQ3_AITEAM.items()}
    write_report(rows, metrics, a.out, info)  # families 1-4 are safe on disk before the long F encodes

    # F (descriptive): the same aiteam base reads the corpus as maxp512 / full2048; questions as encoded at 512 (longdoc_f)
    from longdoc_f import windows
    m, cfg = keep["model"], C.MODELS["aiteam"]
    for tag, size, stride in (("f_maxp512", 512, 256), ("f_full2048", 2048, None)):
        m.max_seq_length = size
        if stride:
            parts = [windows(m.tokenizer, d["text"], size - 2, stride) for d in docs]
            texts, starts = [t for p in parts for t in p], np.cumsum([0] + [len(p) for p in parts[:-1]])
        else:
            texts, starts = [d["text"] for d in docs], one
        torch.cuda.reset_peak_memory_stats()
        t = perf_counter()
        try:
            dv = C.encode(m, texts, cfg["dp"])
        except torch.cuda.OutOfMemoryError:  # T4 15 GB at 2048 tokens: smaller batches give the same vectors
            torch.cuda.empty_cache()
            dv = m.encode([cfg["dp"] + x for x in texts], batch_size=4, normalize_embeddings=True, convert_to_numpy=True,
                          show_progress_bar=False).astype(np.float32)
            info.setdefault("batch_fallback", []).append(tag)
        info["corpus_encode_seconds"][tag] = round(perf_counter() - t, 1)
        info["peak_gpu_mb"][tag], info.setdefault("n_vectors", {})[tag] = C.peak_mb(), len(dv)
        runs[tag] = rank(dv, keep["qv"], starts, doc_ids, qids, rd / f"{tag}.jsonl")
        del dv
        torch.cuda.empty_cache()
        print(f"[{perf_counter() - t0:.0f}s]", tag, "done", flush=True)
    rows += compare_all(a.test_root, [{"family": "F", "seed": None, "a": t, "a_run": runs[t], "b": "aiteam_base",
                                       "b_run": runs["aiteam_base"]} for t in ("f_maxp512", "f_full2048")], a.out)
    metrics.update(run_metrics(a.test_root, {t: runs[t] for t in ("f_maxp512", "f_full2048")}, a.out / "scores"))
    info["seconds"] = round(perf_counter() - t0, 1)
    write_report(rows, metrics, a.out, info)
    print("ALL DONE", info["seconds"], "s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--test-root", type=Path, required=True)
    r.add_argument("--split", type=Path, required=True)
    r.add_argument("--models-root", type=Path, required=True, help="folder holding the fine-tuning kernels' outputs")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--final-test", action="store_true", help="the single locked test run")
    c = sub.add_parser("compare")
    c.add_argument("--dataset-root", type=Path, required=True)
    c.add_argument("--pairs", type=Path, required=True, help="JSON list of {family, seed, a, a_run, b, b_run}")
    c.add_argument("--runs", type=Path, help="JSON {tag: run file} scored alone for the run table")
    c.add_argument("--out", type=Path, required=True)
    g = sub.add_parser("merge")
    g.add_argument("--inputs", type=Path, nargs="+", required=True)
    g.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "run":
        run(a)
    elif a.cmd == "compare":
        a.out.mkdir(parents=True, exist_ok=True)
        rows = compare_all(a.dataset_root, json.loads(a.pairs.read_text(encoding="utf-8")), a.out)
        runs = json.loads(a.runs.read_text(encoding="utf-8")) if a.runs else {}
        write_report(rows, run_metrics(a.dataset_root, {k: Path(p) for k, p in runs.items()}, a.out / "scores"), a.out)
    else:
        reps = [json.loads(p.read_text(encoding="utf-8")) for p in a.inputs]
        a.out.mkdir(parents=True, exist_ok=True)
        rows = [r for rep in reps for r in rep["rows"]]
        assert len({(r["family"], r["seed"], r["a"], r["b"]) for r in rows}) == len(rows), "same comparison in two inputs"
        write_report(rows, {k: v for rep in reps for k, v in rep["runs"].items()}, a.out,
                     {str(p): rep["extra"] for p, rep in zip(a.inputs, reps)})


if __name__ == "__main__":
    main()

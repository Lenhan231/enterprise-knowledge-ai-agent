#!/usr/bin/env python3
"""RQ2 experiment G (README "Thí nghiệm G", dev only): a small student embedding (multilingual-e5-small, 118M) that
reads articles with MaxP 512 (longdoc_f.py windows, article score = max window cosine), fine-tuned on Zalo train and
distilled from the teacher AITeamVN/Vietnamese_Embedding, also read with MaxP 512. Rows:
  teacher_trunc512 : teacher, one vector per article (first 512 tokens) = RQ1 baseline (second reference)
  teacher_maxp512  : teacher MaxP 512 (reference; must reproduce longdoc_f maxp512)
  a_base           : student as published, MaxP
  b_ft             : student + CachedMNRL on (q, gold window, 4 hardest teacher negatives)
  c_ft_kd          : b's loss + DistillKLDivLoss on teacher scores of (gold, 7 negatives), summed
Then per-question latency (student vs teacher; GPU FP16, CPU FP32, CPU int8; 4 threads) on the MaxP window matrix.
--test-root (the one locked test run, README "Dự đoán (ghi trước khi mở test)"): only after every cell has finished
training and its epoch is chosen on dev exactly as without it, the chosen checkpoints and both teacher rows are scored
on test (MaxP 512; same corpus, so the cached teacher vectors are reused). --cache: windows and teacher corpus vectors
shared across invocations (the dev reproduction check of the teacher still runs every time).

  python small_g.py --train-root /content/rq2/train --dev-root /content/rq2/dev --split split.json --out out/ --seed 42
"""
from __future__ import annotations

import argparse
import copy
import gc
import io
import math
import pickle
import shutil
import sys
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np
import train
from evaluate import score, score_ordered, write_run
from latency import stats
from longdoc_f import windows

sys.path.append(str(C.ZL))
from dups import canonical  # noqa: E402

TEACHER = C.MODELS["aiteam"]
# revision = HF main on 2026-12-13 (api/models/intfloat/multilingual-e5-small "sha"); lr = e5 value of common.HP;
# GradCache mini-batch 32 only changes memory, not the loss (README "Train")
STUDENT = dict(name="intfloat/multilingual-e5-small", revision="614241f622f53c4eeff9890bdc4f31cfecc418b3",
               qp="query: ", dp="passage: ", max_len=C.MAX_LEN, lr=C.HP["e5base"]["lr"], mini_batch=32)
STRIDE, TOP, N_KD = 256, 30, 7  # stride as longdoc_f maxp512; teacher top-30 articles; 7 negatives for distillation
F_MAXP512, TOL = 0.8358, 0.005  # longdoc_f.json maxp512 dev nDCG@10 (Colab A100 40 GB, 2026-12-13)
KD_WEIGHT, MARGIN_EQ = 1.0, 0.03  # loss = MNRL + 1.0 * KL; TOST margin as RQ3


def article_windows(tok, docs, cfg, cache_dir: Path):
    """MaxP windows of every article with this model's tokenizer: size = max_len - 2 special - passage-prefix tokens,
    stride 256 (teacher: 510/256 = longdoc_f maxp512). Cached per tokenizer + size. Returns (texts, starts)."""
    size = cfg["max_len"] - 2 - len(tok(cfg["dp"], add_special_tokens=False)["input_ids"])
    path = cache_dir / f"windows_{cfg['name'].replace('/', '_')}_{size}_{STRIDE}.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())
    parts = [windows(tok, d["text"], size, STRIDE) for d in docs]
    out = ([t for p in parts for t in p], np.cumsum([0] + [len(p) for p in parts[:-1]]))
    path.write_bytes(pickle.dumps(out))
    return out


def index_size(n_vectors, dim):
    """Vector store size (arithmetic only): float32 and float16 bytes of the window/article matrix."""
    return {"n_vectors": n_vectors, "dim": dim, "fp32_mb": round(n_vectors * dim * 4 / 2**20, 1),
            "fp16_mb": round(n_vectors * dim * 2 / 2**20, 1)}


def maxp(wv, qv, starts, chunk=256):
    """(n_questions, n_articles) article scores: max window cosine (np.maximum.reduceat, as longdoc_f)."""
    return np.concatenate([np.maximum.reduceat(qv[i: i + chunk] @ wv.T, starts, axis=1) for i in range(0, len(qv), chunk)])


def hard_windows(s, starts, gold, banned, k=TOP, n=N_KD, skip=0):
    """s: teacher cosine of one train question with every window. Gold window = best window of each gold article;
    negatives = the n best teacher articles of the top k by MaxP that are not banned (gold + identical-text copies),
    each as its best window. Returns ({gold article: window}, [negative windows])."""
    ends = np.r_[starts[1:], len(s)]
    best = lambda j: int(starts[j] + np.argmax(s[starts[j]: ends[j]]))
    a = np.maximum.reduceat(s, starts)
    negs = [j for j in np.argsort(-a, kind="stable")[:k] if j not in banned][skip: skip + n]  # skip-top as rq3/train.py
    assert len(negs) == n, ("top", k, "has fewer than", n, "non-gold articles")
    return {g: best(g) for g in gold}, [best(j) for j in negs]


def to_cols(examples, qtext, wtext, cfg, n_neg, labels):
    cols = {"anchor": [cfg["qp"] + qtext[e["query_id"]] for e in examples],
            "positive": [cfg["dp"] + wtext[e["gold"]] for e in examples]}
    for i in range(n_neg):
        cols[f"negative_{i + 1}"] = [cfg["dp"] + wtext[e["negs"][i]] for e in examples]
    if labels:
        cols["label"] = [e["label"] for e in examples]
    return cols


def mnrl_plus_kd(model, weight=KD_WEIGHT):
    """CachedMNRL on (q, gold, 4 negatives) + KD_WEIGHT * DistillKLDivLoss(teacher || student) on (gold, 7 negatives).
    Logits = 20 x cosine for teacher and student (temperature 0.05 = the MNRL scale; KL temperature 1, so no T^2
    factor). Both terms are computed from the same GradCache embeddings, so the batch stays 64 at mini-batch memory."""
    import torch
    from sentence_transformers.losses import CachedMultipleNegativesRankingLoss, DistillKLDivLoss
    from sentence_transformers.util import pairwise_cos_sim

    def scaled_cos(a, b):
        return C.SCALE * pairwise_cos_sim(a, b)

    class Loss(CachedMultipleNegativesRankingLoss):
        def calculate_loss(self, reps, labels=None, *, with_backward=False):
            mnrl = super().calculate_loss(reps[: 2 + C.N_NEG], labels, with_backward=with_backward)
            kd = weight * self.kd.compute_loss_from_embeddings([torch.cat(r).float() for r in reps],
                                                                 labels.float() * C.SCALE)
            if with_backward:
                kd.backward()
                kd = kd.detach()
            return mnrl + kd

    loss = Loss(model, scale=C.SCALE, mini_batch_size=STUDENT["mini_batch"])
    loss.kd = DistillKLDivLoss(model, similarity_fct=scaled_cos, temperature=1.0)
    return loss


class MaxPEval:
    """Encode windows + dev questions, MaxP ranking, eval/score.py raw and collapsed against each reference run."""

    def __init__(self, root, doc_ids, qids, qtexts, out):
        self.root, self.doc_ids, self.qids, self.qtexts, self.out, self.refs = root, doc_ids, qids, qtexts, out, {}

    def __call__(self, tag, model, cfg, wtexts, starts, wv=None):
        import torch
        torch.cuda.synchronize()
        t = perf_counter()
        wv, secs = (C.encode(model, wtexts, cfg["dp"]), perf_counter() - t) if wv is None else (wv, None)
        ranked, sc = {}, {}
        for q, a in zip(self.qids, maxp(wv, C.encode(model, self.qtexts, cfg["qp"]), starts)):
            ranked[q] = score_ordered(self.doc_ids, a, sc.setdefault(q, {}))
        run = self.out / f"run_{tag}.jsonl"
        write_run(run, ranked, sc)
        self.last = wv  # the teacher's window vectors are reused for the training examples
        r = {"n_vectors": len(wv), "index": index_size(*wv.shape), "corpus_encode_seconds": secs and round(secs, 1),
             "peak_gpu_mb": C.peak_mb()}
        for name, ref in [("", None)] * (not self.refs) + list(self.refs.items()):
            for col in (False, True):
                key = "raw" if not col else "collapsed"
                r[f"{key}{name and '_vs_' + name}"] = score(self.root, run, ref,
                                                            self.out / f"score_{tag}{name and '_' + name}{'_c' * col}.json", col)
        m = r[next(k for k in r if k.startswith("raw"))]
        d = m.get("ndcg10_diff_vs_reference") or {}
        print(tag, "nDCG@10 %.4f FE %d hit@1 %.3f r@30 %.3f" % (m["run"]["ndcg@10"], m["run"]["full_evidence_questions"],
              m["run"]["hit@1"], m["run"]["recall@30"]), "diff %+.4f ci90 %s" % (d.get("mean", 0), d.get("ci90")),
              {"vectors": len(wv), "encode_s": r["corpus_encode_seconds"]}, flush=True)
        return r, run


def chosen_checkpoints(trained: dict, n_cells: int, out: Path) -> dict:
    """Test gate: tag -> checkpoint of the epoch chosen on dev, only once every cell has finished training and dev
    selection (train_row keeps only the chosen epoch folder, so that must be the one folder left)."""
    assert n_cells and len(trained) == n_cells, ("test before every cell is trained and selected on dev", len(trained), n_cells)
    for tag, info in trained.items():
        left = sorted(p.name for p in (out / tag).glob("ep*"))
        assert left == [info["chosen_epoch"]] == [Path(info["checkpoint"]).name], (tag, left, info["chosen_epoch"])
    return {tag: info["checkpoint"] for tag, info in trained.items()}


def test_rows(ckpts, test_root, split_path, dev, tvec, tstarts, sw, sstarts, out):
    """Score the dev-chosen checkpoints and the two teacher rows on test (MaxP 512); teacher corpus vectors reused."""
    import torch
    from final_test import open_test
    te = open_test(test_root, split_path, final_test=True)
    assert te["file_hashes"]["corpus.jsonl"] == dev["file_hashes"]["corpus.jsonl"], "test and dev must share the corpus"
    (out / "test").mkdir(parents=True, exist_ok=True)
    tev = MaxPEval(test_root, [d["_id"] for d in te["docs"]], [q["query_id"] for q in te["queries"]],
                   [q["text"] for q in te["queries"]], out / "test")
    rows = {}
    tea = C.load_model(TEACHER, "cuda")
    for tag, starts in (("teacher_trunc512", np.arange(len(te["docs"]))), ("teacher_maxp512", tstarts)):
        rows[tag], tev.refs[tag] = tev(tag, tea, TEACHER, None, starts, wv=tvec[tag])
    tev.refs = {"teacher_maxp512": tev.refs["teacher_maxp512"], "teacher_trunc512": tev.refs["teacher_trunc512"]}
    del tea
    for tag, ck in ckpts.items():
        m = C.load_model(STUDENT, "cuda", ck)
        rows[tag], _ = tev(tag, m, STUDENT, sw, sstarts)
        del m
        gc.collect()
        torch.cuda.empty_cache()
    return rows


def train_row(tag, cols, make_loss, ev, sw, sstarts, out, seed, lr=STUDENT["lr"]):
    """Same schedule as train.py: global batch 64, warmup 10% of real steps, lr 2e-5, fp16, NO_DUPLICATES, max 5 epochs,
    early stopping on dev nDCG@10 (here MaxP, vs teacher MaxP) with patience 1; keeps the best epoch folder only."""
    import torch
    from datasets import Dataset
    from sentence_transformers import (SentenceTransformer, SentenceTransformerTrainer,
                                       SentenceTransformerTrainingArguments)
    from sentence_transformers.training_args import BatchSamplers
    from transformers import TrainerCallback, set_seed

    set_seed(seed)
    ds = Dataset.from_dict(cols)
    model = SentenceTransformer(STUDENT["name"], revision=STUDENT["revision"], device="cuda")
    model.max_seq_length = STUDENT["max_len"]
    n_gpu = torch.cuda.device_count()
    total = C.EPOCHS * math.ceil(len(ds) / C.BATCH)
    args = SentenceTransformerTrainingArguments(
        output_dir=str(out / tag), num_train_epochs=C.EPOCHS, per_device_train_batch_size=C.per_device_batch(n_gpu),
        learning_rate=lr, warmup_steps=int(C.WARMUP * total), weight_decay=C.WEIGHT_DECAY, fp16=True,
        batch_sampler=BatchSamplers.NO_DUPLICATES, save_strategy="no", logging_steps=10, seed=seed, data_seed=seed,
        report_to="none")
    results, epochs = {}, []

    class DevEarlyStop(TrainerCallback):
        def on_train_begin(self, args, state, control, **kw):
            assert state.max_steps == total, ("global batch is not", C.BATCH, state.max_steps, total)

        def on_epoch_begin(self, args, state, control, **kw):
            self.t = perf_counter()

        def on_epoch_end(self, args, state, control, model=None, **kw):
            label, t = f"ep{len(epochs) + 1}", perf_counter()
            path = out / tag / label
            model.save(str(path))
            m = C.load_model(STUDENT, "cuda", str(path))  # scored as a reloaded FP16 checkpoint, as train.py
            r, _ = ev(f"{tag}_{label}", m, STUDENT, sw, sstarts)
            del m
            gc.collect()
            torch.cuda.empty_cache()
            results[label] = {"dense": r["raw_vs_teacher_maxp512"], "all": r}
            epochs.append({"epoch": label, "train_seconds": round(t - self.t, 1), "dev_eval_seconds": round(perf_counter() - t, 1),
                           "ndcg@10": r["raw_vs_teacher_maxp512"]["run"]["ndcg@10"],
                           "loss": next((h["loss"] for h in reversed(state.log_history) if "loss" in h), None)})
            best, stop = train.best_and_stop(results, list(results), C.PATIENCE)
            for l in results:
                if l != best and (out / tag / l).exists():
                    shutil.rmtree(out / tag / l)
            control.should_training_stop = stop

    torch.cuda.reset_peak_memory_stats()
    t = perf_counter()
    trainer = SentenceTransformerTrainer(model=model, args=args, train_dataset=ds, loss=make_loss(model),
                                         callbacks=[DevEarlyStop()])
    trainer.train()
    best, _ = train.best_and_stop(results, list(results), C.PATIENCE)
    info = {"rows": len(ds), "columns": list(cols), "epochs": epochs, "chosen_epoch": best, "checkpoint": str(out / tag / best),
            "steps": trainer.state.global_step, "planned_steps": total, "warmup_steps": int(C.WARMUP * total),
            "train_seconds_incl_dev_eval": round(perf_counter() - t, 1), "peak_gpu_mb_train": C.peak_mb(), "n_gpu": n_gpu,
            "log_history": trainer.state.log_history}
    del trainer, model
    gc.collect()
    torch.cuda.empty_cache()
    return results[best]["all"], info


def time_maxp(model, cfg, texts, n_windows, starts, n_docs, device, k=100):
    """latency.time_questions with a MaxP search: encode the question (batch 1), cosine with every window, max per
    article (scatter_reduce amax: the extra step MaxP pays), topk(100). Window vectors are random unit vectors of the
    right shape (search time does not depend on their values, as latency.py). 3 warm-up questions."""
    import torch
    owner = np.repeat(np.arange(n_docs), np.diff(np.r_[starts, n_windows]))
    wv = torch.nn.functional.normalize(torch.randn(n_windows, model.get_sentence_embedding_dimension(),
                                                   generator=torch.Generator().manual_seed(C.SEED)), dim=1).to(device)
    own = torch.from_numpy(owner).to(device)
    enc, search = [], []
    for i, t in enumerate(texts):
        s = perf_counter()
        qv = C.encode(model, [t], cfg["qp"])[0]
        m = perf_counter()
        a = torch.full((n_docs,), -2.0, device=device).scatter_reduce_(0, own, wv @ torch.from_numpy(qv).to(device), "amax")
        torch.topk(a, k).indices.cpu()  # .cpu() waits for the GPU
        if i >= 3:
            enc.append((m - s) * 1000)
            search.append((perf_counter() - m) * 1000)
    return {"total": stats([e + s for e, s in zip(enc, search)]), "query_encode": stats(enc), "maxp_top100_search": stats(search),
            "n_windows": n_windows, "torch_threads": torch.get_num_threads()}


def latency(models, texts, n_docs, threads):
    """models: name -> (cfg, checkpoint or None, n_windows, starts). GPU FP16, CPU FP32, CPU int8 (as speed_c.py)."""
    import torch
    torch.set_num_threads(threads)
    out = {}
    for name, (cfg, ckpt, n_w, starts) in models.items():
        gpu = C.load_model(cfg, "cuda", ckpt)
        cpu = C.load_model(cfg, "cpu", ckpt)
        int8 = torch.ao.quantization.quantize_dynamic(copy.deepcopy(cpu), {torch.nn.Linear}, dtype=torch.qint8)
        n = sum(p.numel() for p in cpu.parameters())
        buf = io.BytesIO()
        torch.save(int8.state_dict(), buf)  # packed int8 Linear weights + the FP32 rest (embeddings, LayerNorm)
        out[name] = {"params_m": round(n / 1e6, 1), "weights_mb": {"fp32": round(n * 4 / 2**20, 1),
                     "fp16": round(n * 2 / 2**20, 1), "int8_dynamic_state_dict": round(len(buf.getvalue()) / 2**20, 1)}}
        for dev, m, device in (("gpu_fp16", gpu, "cuda"), ("cpu_fp32", cpu, "cpu"), ("cpu_int8", int8, "cpu")):
            out[name][dev] = time_maxp(m, cfg, texts, n_w, starts, n_docs, device)
            print("latency", name, dev, round(out[name][dev]["total"]["median_ms"], 1), "ms", flush=True)
        del gpu, cpu, int8
        gc.collect()
        torch.cuda.empty_cache()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-root", type=Path, required=True)
    ap.add_argument("--dev-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=C.SEED)
    ap.add_argument("--n", type=int, default=100, help="dev questions timed (after 3 warm-up)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--rows", nargs="+", default=["a_base", "b_ft", "c_ft_kd"], help="student rows to run (seeds 43/44: b_ft c_ft_kd)")
    ap.add_argument("--cells", nargs="+", help="grid cells kind:lr[:kd_weight], e.g. b:5e-5 c:5e-5:1 (replaces --rows b_ft/c_ft_kd)")
    ap.add_argument("--skip-top", type=int, default=0, help="drop the k best non-gold teacher articles before taking negatives")
    ap.add_argument("--no-latency", action="store_true", help="skip timing (seed-independent; measured on seed 42)")
    ap.add_argument("--test-root", type=Path, help="the one locked test run: score the dev-chosen checkpoints on test")
    ap.add_argument("--cache", type=Path, help="windows + teacher corpus vectors shared across invocations (default: --out)")
    a = ap.parse_args()
    import sentence_transformers
    import torch
    a.out.mkdir(parents=True, exist_ok=True)
    t0 = perf_counter()
    tr, dv = C.load(a.train_root), C.load(a.dev_root)
    assert tr["file_hashes"]["corpus.jsonl"] == dv["file_hashes"]["corpus.jsonl"], "train and dev must share the corpus"
    split = C.json.loads(a.split.read_text(encoding="utf-8"))
    assert {q["query_id"] for q in dv["queries"]} <= set(split["dev"]), "dev questions only (test stays closed)"
    assert {q["query_id"] for q in tr["queries"]} <= set(split["train"]), "train questions only"
    docs, doc_ids = dv["docs"], [d["_id"] for d in dv["docs"]]
    qids, qtexts = [q["query_id"] for q in dv["queries"]], [q["text"] for q in dv["queries"]]
    ev = MaxPEval(a.dev_root, doc_ids, qids, qtexts, a.out)
    rows, log = {}, lambda *x: print(f"[{perf_counter() - t0:.0f}s]", *x, flush=True)

    # teacher: trunc512 (RQ1 baseline) and MaxP 512 (reference); corpus vectors cached by model, revision and corpus hash
    cache = a.cache or a.out
    cache.mkdir(parents=True, exist_ok=True)
    tea = C.load_model(TEACHER, "cuda")
    tw, tstarts = article_windows(tea.tokenizer, docs, TEACHER, cache)
    key = f"{TEACHER['name'].replace('/', '_')}_{TEACHER['revision'][:8]}_{dv['file_hashes']['corpus.jsonl'][:12]}"
    tvec = {}
    for tag, texts, starts in (("teacher_trunc512", [d["text"] for d in docs], np.arange(len(docs))),
                               ("teacher_maxp512", tw, tstarts)):
        f = cache / f"vec_{tag}_{key}.npy"
        rows[tag], ev.refs[tag] = ev(tag, tea, TEACHER, texts, starts, wv=np.load(f) if a.cache and f.exists() else None)
        tvec[tag] = ev.last
        if a.cache and not f.exists():
            np.save(f, ev.last)
    got = rows["teacher_maxp512"]["raw_vs_teacher_trunc512"]["run"]["ndcg@10"]
    assert abs(got - F_MAXP512) <= TOL, ("teacher MaxP does not reproduce longdoc_f maxp512", got, F_MAXP512)
    ev.refs = {"teacher_maxp512": ev.refs["teacher_maxp512"], "teacher_trunc512": ev.refs["teacher_trunc512"]}
    log("teacher done")

    # training examples from the teacher (train questions only)
    twv = tvec["teacher_maxp512"]
    tq = C.encode(tea, [q["text"] for q in tr["queries"]], TEACHER["qp"])
    canon, index = canonical(docs), {d: i for i, d in enumerate(doc_ids)}
    group = {}
    for d in doc_ids:
        group.setdefault(canon[d], []).append(index[d])
    examples, copies_in_top, q_copy = [], 0, 0
    for i, q in enumerate(tr["queries"]):
        s = twv @ tq[i]
        gold = [index[g] for g in sorted(tr["qrels"][q["query_id"]])]
        banned = {j for g in gold for j in group[canon[doc_ids[g]]]}
        top = set(np.argsort(-np.maximum.reduceat(s, tstarts), kind="stable")[:TOP])
        n = len((banned - set(gold)) & top)
        copies_in_top, q_copy = copies_in_top + n, q_copy + (n > 0)
        gw, negs = hard_windows(s, tstarts, gold, banned, skip=a.skip_top)
        examples += [{"query_id": q["query_id"], "gold": gw[g], "negs": negs,
                      "label": [float(s[gw[g]])] + [float(s[w]) for w in negs]} for g in gold]
    lab = np.array([e["label"] for e in examples])
    train_info = {"questions": len(tr["queries"]), "rows": len(examples), "gold_copies_excluded_in_top30": copies_in_top,
                  "questions_with_gold_copy_in_top30": q_copy, "teacher_cos_gold_mean": float(lab[:, 0].mean()),
                  "teacher_cos_neg1_mean": float(lab[:, 1].mean()), "teacher_cos_neg7_mean": float(lab[:, -1].mean()),
                  "gold_below_a_negative": int((lab[:, 0] < lab[:, 1:].max(1)).sum())}
    log("train examples", train_info)
    del twv, tea
    ev.last = None
    gc.collect()
    torch.cuda.empty_cache()

    # student rows
    base = C.load_model(STUDENT, "cuda")
    sw, sstarts = article_windows(base.tokenizer, docs, STUDENT, cache)
    if "a_base" in a.rows:
        rows["a_base"], _ = ev("a_base", base, STUDENT, sw, sstarts)
    del base
    qtext = {q["query_id"]: q["text"] for q in tr["queries"]}
    from sentence_transformers.losses import CachedMultipleNegativesRankingLoss
    mnrl = lambda m: CachedMultipleNegativesRankingLoss(m, scale=C.SCALE, mini_batch_size=STUDENT["mini_batch"])
    trained = {}
    cells = [c.split(":") for c in a.cells] if a.cells else [[k, str(STUDENT["lr"])] + (["1"] if k == "c" else [])
                                                            for k, t in (("b", "b_ft"), ("c", "c_ft_kd")) if t in a.rows]
    for cell in cells:
        kind, lr = cell[0], float(cell[1])
        w = float(cell[2]) if len(cell) > 2 else KD_WEIGHT
        tag = (f"{kind}_lr{cell[1]}" + (f"_kd{cell[2] if len(cell) > 2 else '1'}" if kind == "c" else "")) if a.cells else \
            {"b": "b_ft", "c": "c_ft_kd"}[kind]
        n_neg, labels, make = (C.N_NEG, False, mnrl) if kind == "b" else (N_KD, True, lambda m, w=w: mnrl_plus_kd(m, w))
        rows[tag], trained[tag] = train_row(tag, to_cols(examples, qtext, tw, STUDENT, n_neg, labels), make, ev, sw, sstarts,
                                            a.out, a.seed, lr)
        trained[tag].update(lr=lr, kd_weight=w if kind == "c" else None)
        log(tag, "chosen", trained[tag]["chosen_epoch"], "lr", lr, "kd", w if kind == "c" else None)

    test = None
    if a.test_root:  # after every cell's dev selection; nothing below feeds back into any choice
        test = test_rows(chosen_checkpoints(trained, len(cells), a.out), a.test_root, a.split, dv, tvec, tstarts, sw, sstarts, a.out)
    del tvec
    lat = None if a.no_latency else latency({"student": (STUDENT, trained["c_ft_kd"]["checkpoint"], len(sw), sstarts),
                   "teacher": (TEACHER, None, len(tw), tstarts)}, qtexts[: a.n + 3], len(docs), a.threads)
    meta = {"teacher": f"{TEACHER['name']}@{TEACHER['revision']}", "student": f"{STUDENT['name']}@{STUDENT['revision']}",
            "seed": a.seed, "skip_top": a.skip_top, "n_dev": len(qids), "windows": {"stride": STRIDE, "teacher": len(tw), "student": len(sw)},
            "f_maxp512_reference": F_MAXP512, "tolerance": TOL, "kd": {"weight": KD_WEIGHT, "logit_scale": C.SCALE,
            "kl_temperature": 1.0, "negatives": N_KD, "mnrl_negatives": C.N_NEG, "top": TOP},
            "hp": {"lr": STUDENT["lr"], "batch": C.BATCH, "max_epochs": C.EPOCHS, "patience": C.PATIENCE, "warmup": C.WARMUP,
                   "weight_decay": C.WEIGHT_DECAY, "mini_batch": STUDENT["mini_batch"], "max_len": C.MAX_LEN},
            "gpu": torch.cuda.get_device_name(), "torch": torch.__version__, "sentence_transformers": sentence_transformers.__version__,
            "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None),
            "seconds": round(perf_counter() - t0, 1)}
    C.write_json(a.out / "small_g.json", {"meta": meta, "train_examples": train_info, "rows": rows, "training": trained,
                                          "latency": lat, "test": test})
    for tag, r in rows.items():  # first reference: teacher MaxP for the students, trunc512 for teacher MaxP
        key = next(k for k in r if k.startswith("raw"))
        d = r[key].get("ndcg10_diff_vs_reference") or {}
        ci = d.get("ci90")
        w = lat and lat["teacher" if tag.startswith("teacher") else "student"]["weights_mb"]
        print("ROW", tag, "nDCG@10 %.4f" % r[key]["run"]["ndcg@10"], key, "diff %+.4f ci90 %s within ±%.2f: %s"
              % (d.get("mean", 0), ci, MARGIN_EQ, bool(ci) and -MARGIN_EQ < ci[0] and ci[1] < MARGIN_EQ),
              "| index", r["index"], "| weights MB", w, flush=True)
    print("DONE", meta["seconds"], "s", flush=True)


if __name__ == "__main__":
    main()

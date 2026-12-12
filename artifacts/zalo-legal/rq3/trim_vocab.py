#!/usr/bin/env python3
"""RQ3 student compression, step 1: keep only the vocabulary pieces the texts use (Abdaoui et al. 2020, "Load What You Need").

The XLM-R vocabulary has 250,002 pieces for 100 languages; in mminilm they are 96M of its 118M parameters. Pieces are
counted on --roots (corpus + questions, e.g. Zalo train and dev) and --doc-roots (corpus only, e.g. Trung Lam, whose
questions are test). The tokenizer stays the same Unigram model over the kept pieces, so a text whose pieces were all
kept is cut exactly as before and scores exactly as before; a text with a dropped piece is cut into kept pieces instead.
--check-roots only reports how many of their question pieces were dropped (test questions never choose the vocabulary).
--keep latin instead keeps every piece without a non-Latin letter (Vietnamese is Latin script), whatever the texts: new
documents in Vietnamese never meet a dropped piece, at the cost of a larger vocabulary.

  python trim_vocab.py --model mminilm|<folder> --roots /tmp/zalo/train /tmp/zalo/dev --doc-roots <trunglam> \
      --check-roots /tmp/zalo/test --out trimmed/
"""
import argparse
import json
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rq1"))
import torch  # noqa: E402
from sentence_transformers import CrossEncoder  # noqa: E402

from rerank import load_ce  # noqa: E402
from run import load  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--roots", type=Path, nargs="+", required=True, help="corpus and questions choose the vocabulary")
    ap.add_argument("--doc-roots", type=Path, nargs="*", default=[], help="only the corpus chooses the vocabulary")
    ap.add_argument("--check-roots", type=Path, nargs="*", default=[], help="report dropped pieces in these questions")
    ap.add_argument("--keep", choices=["used", "latin"], default="used", help="pieces the texts use, or all Latin-script pieces")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    ce = load_ce(args.model, "cpu")
    tok = ce.tokenizer
    pieces = lambda texts: tok(sorted(set(texts)), add_special_tokens=False)["input_ids"]
    texts, qtexts = [], []
    for root in args.roots + args.doc_roots:
        d = load(root)
        qtexts += [q["text"] for q in d["queries"]] if root in args.roots else []
        texts += [x["text"] for x in d["docs"]]
    texts += qtexts
    if args.keep == "used":
        keep = sorted(set(tok.all_special_ids).union(*pieces(texts)))  # ids 0-3 (<s> <pad> </s> <unk>) stay 0-3
    else:
        latin = lambda p: all(not c.isalpha() or "LATIN" in unicodedata.name(c, "") for c in p.replace("\u2581", ""))
        vocab = json.loads(tok.backend_tokenizer.to_str())["model"]["vocab"]
        keep = sorted(set(tok.all_special_ids) | {i for i, (p, _) in enumerate(vocab) if latin(p)})
    new = {old: i for i, old in enumerate(keep)}

    tj = json.loads(tok.backend_tokenizer.to_str())
    tj["model"]["vocab"] = [tj["model"]["vocab"][i] for i in keep]
    tj["model"]["unk_id"] = new[tj["model"]["unk_id"]]
    for t in tj["added_tokens"]:
        t["id"] = new[t["id"]]
    for k in ("sep", "cls"):
        if k in (tj.get("post_processor") or {}):
            tj["post_processor"][k][1] = new[tj["post_processor"][k][1]]

    sample = sorted(set(texts))[::50]
    pairs = [(qtexts[i * 7 % len(qtexts)], sample[i]) for i in range(200)]  # (question, passage), as in reranking
    ref = torch.tensor(ce.predict(pairs))  # before the embedding is cut in place
    before = sum(p.numel() for p in ce.model.parameters())
    rows = ce.model.get_input_embeddings().weight.data[keep].clone()
    ce.model.resize_token_embeddings(len(keep))
    ce.model.get_input_embeddings().weight.data.copy_(rows)
    ce.save_pretrained(str(args.out))
    (args.out / "tokenizer.json").write_text(json.dumps(tj, ensure_ascii=False), encoding="utf-8")
    (args.out / "sentencepiece.bpe.model").unlink(missing_ok=True)
    cfg = json.loads((args.out / "tokenizer_config.json").read_text(encoding="utf-8"))
    cfg["added_tokens_decoder"] = {str(new[int(k)]): v for k, v in cfg.get("added_tokens_decoder", {}).items()}
    (args.out / "tokenizer_config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")

    # Check: the trimmed tokenizer cuts every vocabulary text into the same pieces (renumbered), and scores do not move
    t2 = CrossEncoder(str(args.out), device="cpu")
    same = sum([new.get(i) for i in a] == b for a, b in zip(pieces(sample), t2.tokenizer(sample, add_special_tokens=False)["input_ids"]))
    texts_with_dropped = sum(any(i not in new for i in a) for a in pieces(texts))
    diff = float(abs(ref - torch.tensor(t2.predict(pairs))).max())
    report = {"model": args.model, "vocab_before": len(tok), "vocab_after": len(keep),
              "params_before_m": round(before / 1e6, 1), "params_after_m": round(sum(p.numel() for p in t2.model.parameters()) / 1e6, 1),
              "keep": args.keep, "same_pieces_on_sample": same, "sample_texts": len(sample),
              "vocab_texts_with_dropped_piece": texts_with_dropped, "vocab_texts": len(set(texts)), "max_score_diff_200_pairs": diff, "check": {}}
    for root in args.check_roots:
        qs = [q["text"] for q in load(root)["queries"]]
        ids = pieces(qs)
        dropped = [sum(i not in new for i in a) for a in ids]
        report["check"][str(root)] = {"questions": len(qs), "questions_with_dropped_piece": sum(x > 0 for x in dropped),
                                      "dropped_pieces": sum(dropped), "pieces": sum(map(len, ids))}
    (args.out / "trim_report.json").write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    assert args.keep == "latin" or (same == len(sample) and diff < 1e-4), "trimmed model differs"


if __name__ == "__main__":
    main()

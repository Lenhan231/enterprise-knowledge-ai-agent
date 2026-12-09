"""Run one judge over a small pilot lot (cases: id, q, gold, cand) and write one JSON line per case.
Prompt, request format, parser and loading config follow the v5 run in judge_eval50.py (unchanged)."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge_eval50 import KEYS, parse  # noqa: E402  (stdlib-only module; same parser as the 50-case run)

# key -> (repo id, pinned revision, loader). Ministral from results/summary.csv; SEA-LION revisions pinned 2026-12-09 for the pilot (v5 revisions were not recorded).
# Gemma/Llama repo ids are the public AI Singapore ids (checked on Hugging Face 2026-12-09, ungated).
JUDGES = {
    "gemma": ("aisingapore/Gemma-SEA-LION-v3-9B-IT", "c519e6d7bdb03cb530e76690600bae4327fc63fb", "causal"),
    "ministral": ("mistralai/Ministral-3-8B-Instruct-2512-BF16", "fb3313d27dd71163eb24636a1845883489b542f2", "mistral3"),
    "llama": ("aisingapore/Llama-SEA-LION-v3-8B-IT", "8c47429ff91723eb72dc2845e6d6f47ef6d49e18", "causal"),
}
MAX_NEW_TOKENS = 384
MAX_TIME_S = 65


def request_text(case):
    """Same request payload as judge_eval50 (question/reference/candidate), built from a pilot case."""
    return json.dumps({"question": case["q"], "reference": case["gold"], "candidate": case["cand"]}, ensure_ascii=False)


def result_row(case_id, model_id, raw):
    row = {"id": case_id, "model": model_id, "valid": False, **{k: None for k in KEYS}, "raw": raw}
    try:
        row.update(parse(raw), valid=True)
    except (ValueError, KeyError, TypeError, AssertionError):
        pass
    return row


def load_cases(path):
    cases = json.loads(Path(path).read_text(encoding="utf-8"))
    for c in cases:
        missing = {"id", "q", "gold", "cand"} - set(c)
        if missing:
            raise ValueError(f"case {c.get('id')} lacks {sorted(missing)}")
    return cases


def run(key, cases_path, out_path):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    assert torch.cuda.is_available(), "Kaggle GPU required"
    model_id, revision, loader = JUDGES[key]
    cases = load_cases(cases_path)
    system = (Path(__file__).with_name("judge_prompt.md")).read_bytes().decode("utf-8")
    tok = AutoTokenizer.from_pretrained(model_id, revision=revision, trust_remote_code=False)

    def chat_for(case):
        req = request_text(case)
        try:
            return tok.apply_chat_template([dict(role="system", content=system), dict(role="user", content=req)],
                                           tokenize=False, add_generation_prompt=True)
        except Exception as e:
            if "system" not in str(e).lower() and "alternate" not in str(e).lower():
                raise
            return tok.apply_chat_template([dict(role="user", content=system + "\n\n" + req)],
                                           tokenize=False, add_generation_prompt=True)

    qs = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16)
    if loader == "mistral3":  # multimodal checkpoint, text only
        from transformers import Mistral3ForConditionalGeneration as Loader
    else:
        Loader = AutoModelForCausalLM
    model = Loader.from_pretrained(model_id, revision=revision, trust_remote_code=False, use_safetensors=True,
                                   device_map={"": 0}, quantization_config=qs).eval()
    t = time.monotonic()
    with open(out_path, "w", encoding="utf-8") as out:
        for i, case in enumerate(cases, 1):
            batch = tok(chat_for(case), add_special_tokens=False, return_tensors="pt").to("cuda")
            n = batch.input_ids.shape[1]
            with torch.inference_mode():
                gen = model.generate(**batch, max_new_tokens=MAX_NEW_TOKENS, max_time=MAX_TIME_S, do_sample=False,
                                     pad_token_id=tok.eos_token_id)
            raw = tok.decode(gen[0, n:], skip_special_tokens=True)
            out.write(json.dumps(result_row(case["id"], model_id, raw), ensure_ascii=False) + "\n")
            out.flush()
            print(f"{key}: {i}/{len(cases)} (+{time.monotonic() - t:.0f}s)", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", required=True)
    ap.add_argument("--model", required=True, choices=sorted(JUDGES))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    run(a.model, a.cases, a.out)

"""Generate validation answers for Base or Fine-tuned with the same prompt and greedy decoding."""
import json
import re

from config import (FEWSHOT_K, FEWSHOT_MAX_INPUT_TOKENS, FEWSHOT_SEED, INSUFFICIENT_ANSWER, MAX_NEW_TOKENS,
                    MAX_SEQUENCE_TOKENS, model_spec)
from methods.common import (chat_messages, fewshot_examples, fewshot_messages, judge_text, load_base_model, load_processor,
                            normalize_citations, template_batch, to_model_device)
from tools.data import load


def generate(model_name, data_dir, adapter_dir, out, model_key, rows_file=None, test=None):
    import os
    os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")  # long few-shot prefill fragments memory
    import torch
    data = load(data_dir) if data_dir else None
    if rows_file:  # public side check: no package manifest involved
        from tools.viquad import load_rows
        rows = load_rows(rows_file)
    elif test:  # frozen test package: its own pinned manifest; data_dir still supplies fewshot train rows
        rows = load(test[0], test[1])["test.jsonl"]
    else:
        rows = data["validation.jsonl"]
    examples = fewshot_examples(data["train.jsonl"]) if model_name == "fewshot" else None  # train rows only
    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required")
    family = model_spec(model_key)["family"]
    processor = load_processor(model_key)
    build = (lambda row: fewshot_messages(examples, row, family)) if examples else (lambda row: chat_messages(row["system"], row["user"], family))
    limit = FEWSHOT_MAX_INPUT_TOKENS if examples else MAX_SEQUENCE_TOKENS - MAX_NEW_TOKENS
    batches = [(row, template_batch(processor, build(row), True, family)) for row in rows]
    for row, batch in batches:
        if batch["input_ids"].shape[-1] > limit:
            raise ValueError(f"Input length limit exceeded: {row['sample_id']}")
    model = load_base_model(torch, model_key, all_gpus=bool(examples))
    if model_name == "finetuned":
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter_dir)
    model.eval()
    if out.exists():
        raise FileExistsError(out)
    if examples:
        sidecar = out.with_name(out.name + ".fewshot.json")
        sidecar.write_text(json.dumps({"k": FEWSHOT_K, "seed": FEWSHOT_SEED, "example_ids": [e["sample_id"] for e in examples]},
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with out.open("x", encoding="utf-8") as stream:
        for row, cpu_batch in batches:
            inputs = to_model_device(torch, model, cpu_batch)
            with torch.inference_mode():
                generated = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=False, use_cache=True)
            raw = processor.batch_decode(generated[:, inputs["input_ids"].shape[-1]:], skip_special_tokens=True)[0].strip()
            answer = normalize_citations(re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip())
            numbers = [int(value) for value in re.findall(r"\[S(\d+)\]", answer)]
            supplied = row["supplied_chunk_ids"]
            cited_ids = [supplied[number - 1] for number in numbers if 1 <= number <= len(supplied)] + [f"invalid-source-{number}" for number in numbers if not 1 <= number <= len(supplied)]
            result = {"id": row["sample_id"], "model": model_name, "model_key": model_key, "answer": answer, "judge_answer": judge_text(answer),
                      "cited_ids": cited_ids, "refused": answer == INSUFFICIENT_ANSWER}
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")

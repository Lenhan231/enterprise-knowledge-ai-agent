"""Generate validation answers for Base or Fine-tuned with the same prompt and greedy decoding."""
import json
import re

from config import INSUFFICIENT_ANSWER, MAX_NEW_TOKENS, MAX_SEQUENCE_TOKENS, model_spec
from methods.common import (chat_messages, judge_text, load_base_model, load_processor,
                            normalize_citations, template_batch, to_model_device)
from tools.data import load


def generate(model_name, data_dir, adapter_dir, out, model_key):
    import torch
    rows = load(data_dir)["validation.jsonl"]
    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required")
    family = model_spec(model_key)["family"]
    processor = load_processor(model_key)
    batches = [(row, template_batch(processor, chat_messages(row["system"], row["user"], family), True, family)) for row in rows]
    for row, batch in batches:
        if batch["input_ids"].shape[-1] > MAX_SEQUENCE_TOKENS - MAX_NEW_TOKENS:
            raise ValueError(f"Input length limit exceeded: {row['sample_id']}")
    model = load_base_model(torch, model_key)
    if model_name == "finetuned":
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter_dir)
    model.eval()
    if out.exists():
        raise FileExistsError(out)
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

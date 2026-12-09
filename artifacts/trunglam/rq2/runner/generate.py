"""Generate pinned RQ2 validation predictions for one model."""
import argparse
import json
import re
import unicodedata
from pathlib import Path
from .sft import (INSUFFICIENT_ANSWER, MAX_NEW_TOKENS, MAX_SEQUENCE_TOKENS,
                  MODEL_REPO, MODEL_REVISION, chat_messages, load_base_model,
                  load_rows, template_batch, to_model_device)

# Copy of CITATION_PATTERN in production core/agents/knowledge/rag_service.py.
CITATION = re.compile(r"\[\s*(?:(?:source|nguồn)\s*:\s*)?([A-Z]\d+)\s*\]"
                      r"|【\s*(?:(?:source|nguồn)\s*:\s*)?([A-Z]\d+)\s*】", re.IGNORECASE)


def normalize_citations(answer):
    visible = "".join(char for char in answer if unicodedata.category(char) != "Cf")
    return CITATION.sub(lambda m: f"[{(m[1] or m[2]).upper()}]", visible)


def judge_text(answer):
    """The answer as the judge sees it: content only, no source markers."""
    return re.sub(r"[ \t]*\[[A-Z]\d+\]", "", normalize_citations(answer)).strip()


def run(model_name, data_dir, adapter_dir, out):
    import torch
    from transformers import AutoProcessor
    rows = load_rows(data_dir)["validation.jsonl"]
    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required")
    processor = AutoProcessor.from_pretrained(MODEL_REPO, revision=MODEL_REVISION)
    batches = [(row, template_batch(processor, chat_messages(row["system"], row["user"]), True)) for row in rows]
    for row, batch in batches:
        if batch["input_ids"].shape[-1] > MAX_SEQUENCE_TOKENS - MAX_NEW_TOKENS:
            raise ValueError(f"Input length limit exceeded: {row['sample_id']}")
    model = load_base_model(torch)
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
            result = {"id": row["sample_id"], "model": model_name, "answer": answer, "judge_answer": judge_text(answer),
                      "cited_ids": cited_ids, "refused": answer == INSUFFICIENT_ANSWER}
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=("base", "finetuned"), required=True)
    parser.add_argument("--split", choices=("validation",), required=True)
    parser.add_argument("--adapter-dir", type=Path)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.model == "finetuned" and args.adapter_dir is None:
        parser.error("--adapter-dir is required for finetuned")
    run(args.model, args.data_dir, args.adapter_dir, args.out)

if __name__ == "__main__":
    main()

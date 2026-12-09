"""Pinned RQ2 Qwen LoRA training; data stays outside this repository."""
import argparse
import hashlib
import json
import random
import re
from pathlib import Path

MODEL_REPO = "Qwen/Qwen3.5-4B"
MODEL_REVISION = "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a"
MODEL_LOADING = "fp16"
EXPECTED_MANIFEST_SHA256 = "52ee20faba79e6b83e68883a30d0ae89400650eccf2069162ca50b3dea145791"
EXPECTED_CORPUS_SHA256 = "4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4"
EXPECTED_FILES = {'train.jsonl': '277a16726dc1f6679291a636979da20bbb51482dc7d42ccc75c62b8cab5f963f', 'train-typo-candidates.jsonl': 'ab980d67022c424fc6df3e4eae777c250cae7258790090659f7f2a3d0189c1a7', 'validation.jsonl': '774f8f519b9ae83a56eac40b34d84260629a3df83d45dcdbce6c86c0bbc4d543'}
SOURCE_BASE_COMMIT = "1865dac21fb57775531a59c3a36c9e58ac19d6a5"
PRODUCT_PROMPT_SHA256 = "a46a8c2c0417a7eaeb678aea192b48902a95000119e47bda0fb159da843af37d"
INSUFFICIENT_ANSWER = "Thông tin trong các tài liệu được phép truy cập chưa đủ để trả lời câu hỏi này."
MAX_SEQUENCE_TOKENS = 2176
MAX_NEW_TOKENS = 288
SEED = 42
EPOCHS = 3
LEARNING_RATE = 5e-5
LORA_R, LORA_ALPHA, LORA_DROPOUT = 8, 16, 0.05
PROJECTIONS = ("q_proj", "k_proj", "v_proj", "o_proj")
BATCH_SIZE = 1
GRADIENT_ACCUMULATION_STEPS = 1
WEIGHT_DECAY = 0.01


def read_pinned(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"SHA-256 mismatch: {path.name}")
    return data


def manifest_files_ok(manifest):
    files = manifest.get("files")
    return isinstance(files, dict) and all(files.get(name) == digest for name, digest in EXPECTED_FILES.items())


def load_rows(root):
    if json.loads((root / "manifest.json").read_bytes()).get("schema") == "rq2-clean-v2":
        from ..data.clean_schema import load_clean_rows
        return load_clean_rows(root)
    manifest = json.loads(read_pinned(root / "manifest.json", EXPECTED_MANIFEST_SHA256))
    if (manifest.get("schema_version") != 4 or manifest.get("counts") !=
            {"train": 232, "train-typo-candidates": 145, "validation": 47} or
            manifest.get("product_prompt_sha256") != PRODUCT_PROMPT_SHA256 or
            manifest.get("insufficient_answer") != INSUFFICIENT_ANSWER or
            not manifest_files_ok(manifest)):
        raise ValueError("Unexpected manifest contract")
    corpus = [json.loads(line) for line in read_pinned(root / "corpus.jsonl", EXPECTED_CORPUS_SHA256).decode().splitlines() if line.strip()]
    corpus_ids = {row["_id"] for row in corpus}
    if len(corpus) != 619 or len(corpus_ids) != len(corpus):
        raise ValueError("Unexpected corpus chunk IDs")
    rows = {name: [json.loads(line) for line in read_pinned(root / name, digest).decode().splitlines() if line.strip()]
            for name, digest in EXPECTED_FILES.items()}
    expected_types = {"train.jsonl": {"answer_from_evidence": 208, "state_insufficient_evidence": 24},
                      "train-typo-candidates.jsonl": {"answer_from_evidence": 145},
                      "validation.jsonl": {"answer_from_evidence": 42, "state_insufficient_evidence": 5}}
    for name, cohort in rows.items():
        if {kind: sum(row["row_type"] == kind for row in cohort) for kind in expected_types[name]} != expected_types[name]:
            raise ValueError(f"Unexpected row types: {name}")
        if len(cohort) != manifest["counts"][name.removesuffix(".jsonl")]:
            raise ValueError(f"Unexpected row count: {name}")
        if len({row["sample_id"] for row in cohort}) != len(cohort):
            raise ValueError(f"Duplicate sample IDs: {name}")
        for row in cohort:
            if row["split"] != ("validation" if name == "validation.jsonl" else "train"):
                raise ValueError("Unexpected split")
            if row["variant_type"] != ("typo_candidate" if name == "train-typo-candidates.jsonl" else "original"):
                raise ValueError("Unexpected variant")
            if row["answerable"] != (row["row_type"] == "answer_from_evidence"):
                raise ValueError("Answerability mismatch")
            if hashlib.sha256(row["system"].encode()).hexdigest() != PRODUCT_PROMPT_SHA256:
                raise ValueError("Product prompt mismatch")
            supplied = row["supplied_chunk_ids"]
            gold = set(row["gold_evidence_ids"])
            if len(supplied) < 5 or len(supplied) != len(set(supplied)) or not set(supplied) <= corpus_ids:
                raise ValueError(f"invalid supplied chunks: {row['sample_id']}")
            markers = re.findall(r"\[S(\d+)\]", row["target"])
            mapped = []
            for marker in markers:
                index = int(marker) - 1
                if index < 0 or index >= len(supplied):
                    raise ValueError(f"citation outside supplied sources: {row['sample_id']}")
                mapped.append(supplied[index])
            if row["answerable"]:
                if not gold or not gold <= set(supplied) or set(mapped) != gold:
                    raise ValueError(f"gold/citation mismatch: {row['sample_id']}")
            elif row["row_type"] != "state_insufficient_evidence" or row["target"] != INSUFFICIENT_ANSWER or markers:
                raise ValueError(f"invalid insufficient target: {row['sample_id']}")
            source_markers = re.findall(r"(?m)^\[(S\d+)\]\nTài liệu:", row["user"])
            if source_markers != [f"S{i}" for i in range(1, len(supplied) + 1)]:
                raise ValueError(f"user source numbering mismatch: {row['sample_id']}")
    train = rows["train.jsonl"] + rows["train-typo-candidates.jsonl"]
    validation = rows["validation.jsonl"]
    train_gold = {cid for row in train for cid in row["gold_evidence_ids"]}
    validation_gold = {cid for row in validation for cid in row["gold_evidence_ids"]}
    train_supplied = {cid for row in train for cid in row["supplied_chunk_ids"]}
    validation_supplied = {cid for row in validation for cid in row["supplied_chunk_ids"]}
    if train_gold & validation_supplied or validation_gold & train_supplied:
        raise ValueError("Train/validation gold leakage")
    return rows


def chat_messages(system, user):
    # Same input as production: one user message holding the filled prompt template.
    context, question = user.removeprefix("Nguồn:\n").rsplit("\n\nCâu hỏi:\n", 1)
    prompt = system.format(context=context, question=question.removesuffix("\n\nTrả lời bằng tiếng Việt:"))
    return [{"role": "user", "content": [{"type": "text", "text": prompt}]}]


def template_batch(processor, messages, add_generation_prompt):
    return processor.apply_chat_template(
        messages, add_generation_prompt=add_generation_prompt, tokenize=True,
        return_dict=True, return_tensors="pt", processor_kwargs={"truncation": False},
        enable_thinking=False,
    )


def load_base_model(torch):
    from transformers import AutoModelForMultimodalLM
    return AutoModelForMultimodalLM.from_pretrained(
        MODEL_REPO, revision=MODEL_REVISION, device_map="auto", low_cpu_mem_usage=True,
        dtype=torch.float16, max_memory={0: "12GiB", "cpu": "24GiB"},
    )


def to_model_device(torch, model, batch):
    device = model.get_input_embeddings().weight.device
    return {key: value.to(device) for key, value in batch.items() if torch.is_tensor(value)}


def training_sequence(torch, processor, row):
    messages = chat_messages(row["system"], row["user"])
    prefix = template_batch(processor, messages, True)["input_ids"]
    full = template_batch(processor, messages + [{"role": "assistant", "content": row["target"]}], False)
    ids = full["input_ids"]
    prefix_len = int(prefix.shape[-1])
    if prefix_len >= ids.shape[-1] or not torch.equal(ids[0, :prefix_len], prefix[0]):
        raise ValueError(f"Chat template has no matching supervised suffix: {row['sample_id']}")
    labels = ids.clone()
    labels[:, :prefix_len] = -100
    return {**full, "labels": labels}


def run(data_dir, out_dir):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoProcessor

    rows = load_rows(data_dir)
    train = rows["train.jsonl"]  # typo variants change one word only; not trained on
    if not torch.cuda.is_available():
        raise RuntimeError("A CUDA GPU is required")
    random.seed(SEED)
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    processor = AutoProcessor.from_pretrained(MODEL_REPO, revision=MODEL_REVISION)
    batches = [(row["sample_id"], training_sequence(torch, processor, row)) for row in train]
    for sample_id, batch in batches:
        if batch["input_ids"].shape[-1] > MAX_SEQUENCE_TOKENS:
            raise ValueError(f"Input length limit exceeded: {sample_id}")
    model = load_base_model(torch)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    if hasattr(model, "enable_input_require_grads"):
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(
        r=LORA_R, lora_alpha=LORA_ALPHA, lora_dropout=LORA_DROPOUT,
        target_modules=list(PROJECTIONS), bias="none", task_type="CAUSAL_LM",
    ))
    parameters = [parameter for parameter in model.parameters() if parameter.requires_grad]
    optimizer = torch.optim.AdamW(parameters, lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    model.train()
    for epoch in range(EPOCHS):
        order = list(range(len(batches)))
        random.Random(SEED + epoch).shuffle(order)
        for idx in order:
            sample_id, cpu_batch = batches[idx]
            batch = to_model_device(torch, model, cpu_batch)
            optimizer.zero_grad(set_to_none=True)
            shifted_labels = batch["labels"][:, 1:]
            answer_positions = (shifted_labels[0] != -100).nonzero(as_tuple=True)[0]
            model_batch = {key: value for key, value in batch.items() if key != "labels"}
            output = model(**model_batch, logits_to_keep=answer_positions, use_cache=False)
            loss = torch.nn.functional.cross_entropy(
                output.logits.float().reshape(-1, output.logits.shape[-1]),
                shifted_labels[:, answer_positions].reshape(-1), ignore_index=-100,
            )
            if not torch.isfinite(loss):
                raise FloatingPointError(f"Non-finite loss: epoch={epoch + 1} sample={sample_id}")
            loss.backward()
            torch.nn.utils.clip_grad_norm_(parameters, 1.0)
            optimizer.step()
        torch.cuda.empty_cache()
    model.config.use_cache = True
    out_dir.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(out_dir)
    processor.save_pretrained(out_dir)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.data_dir, args.out_dir)

if __name__ == "__main__":
    main()

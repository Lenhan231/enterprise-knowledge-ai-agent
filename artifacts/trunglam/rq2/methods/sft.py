"""RQ2 LoRA training on train.jsonl; data stays outside this repository."""
import random

from config import (EPOCHS, GRAD_CLIP, LEARNING_RATE, LORA_ALPHA, LORA_DROPOUT, LORA_R, MAX_SEQUENCE_TOKENS,
                    MODEL_REPO, MODEL_REVISION, PROJECTIONS, SEED, WEIGHT_DECAY)
from methods.common import chat_messages, load_base_model, template_batch, to_model_device
from tools.data import load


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


def train(data_dir, out_dir):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoProcessor

    rows = load(data_dir)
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
            torch.nn.utils.clip_grad_norm_(parameters, GRAD_CLIP)
            optimizer.step()
        torch.cuda.empty_cache()
    model.config.use_cache = True
    out_dir.mkdir(parents=True, exist_ok=False)
    model.save_pretrained(out_dir)
    processor.save_pretrained(out_dir)

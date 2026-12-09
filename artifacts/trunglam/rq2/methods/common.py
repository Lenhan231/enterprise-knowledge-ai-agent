"""Helpers shared by training and generation: prompt rendering, model loading and citation handling."""
import re
import unicodedata

import random

from config import FEWSHOT_K, FEWSHOT_SEED, LLAMA_DATE_STRING, MAX_MEMORY, model_spec

# Copy of CITATION_PATTERN in production core/agents/knowledge/rag_service.py.
CITATION = re.compile(r"\[\s*(?:(?:source|nguồn)\s*:\s*)?([A-Z]\d+)\s*\]"
                      r"|【\s*(?:(?:source|nguồn)\s*:\s*)?([A-Z]\d+)\s*】", re.IGNORECASE)


def chat_messages(system, user, family="qwen3.5"):
    # Same input as production: one user message holding the filled prompt template.
    context, question = user.removeprefix("Nguồn:\n").rsplit("\n\nCâu hỏi:\n", 1)
    prompt = system.format(context=context, question=question.removesuffix("\n\nTrả lời bằng tiếng Việt:"))
    # The prompt text is identical for every family; only the message container differs.
    content = prompt if family == "llama" else [{"type": "text", "text": prompt}]
    return [{"role": "user", "content": content}]


def fewshot_examples(train_rows, k=FEWSHOT_K, seed=FEWSHOT_SEED):
    """k-1 answerable + 1 refusal row from train: shortest half by prompt length, then seeded sample."""
    rng = random.Random(seed)
    picked = []
    for answerable, count in ((True, k - 1), (False, 1)):
        pool = sorted((r for r in train_rows if bool(r["answerable"]) is answerable), key=lambda r: r["sample_id"])
        pool = sorted(pool, key=lambda r: (len(chat_messages(r["system"], r["user"], "llama")[0]["content"]), r["sample_id"]))
        pool = pool[:max(count, len(pool) // 2)]
        picked += rng.sample(pool, count)
    return picked


def fewshot_messages(examples, row, family="qwen3.5"):
    """[u1, a1, ..., u_real]: each example is a production-style prompt followed by its gold answer verbatim."""
    messages = []
    for example in examples:
        messages += chat_messages(example["system"], example["user"], family)
        messages.append({"role": "assistant", "content": example["target"]})
    return messages + chat_messages(row["system"], row["user"], family)


def template_batch(processor, messages, add_generation_prompt, family="qwen3.5"):
    if family == "llama":
        # Llama 3.2's template writes today's date into the system header; pin it so inputs do not change by run day.
        return processor.apply_chat_template(
            messages, add_generation_prompt=add_generation_prompt, tokenize=True,
            return_dict=True, return_tensors="pt", date_string=LLAMA_DATE_STRING,
        )
    return processor.apply_chat_template(
        messages, add_generation_prompt=add_generation_prompt, tokenize=True,
        return_dict=True, return_tensors="pt", processor_kwargs={"truncation": False},
        enable_thinking=False,
    )


def load_processor(key):
    spec = model_spec(key)
    if spec["family"] == "llama":
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(spec["repo"], revision=spec["revision"])
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        return tokenizer
    from transformers import AutoProcessor
    return AutoProcessor.from_pretrained(spec["repo"], revision=spec["revision"])


def load_base_model(torch, key, all_gpus=False):
    """all_gpus spreads layers over every visible GPU (same fp16 weights and kernels); used for long few-shot
    prompts, whose full-attention prefill does not fit beside the weights on one 15 GB T4."""
    spec = model_spec(key)
    memory = dict(MAX_MEMORY)
    if all_gpus:
        memory.update({index: MAX_MEMORY[0] for index in range(torch.cuda.device_count())})
    if spec["family"] == "llama":
        from transformers import AutoModelForCausalLM as Auto
    else:
        from transformers import AutoModelForMultimodalLM as Auto
    return Auto.from_pretrained(
        spec["repo"], revision=spec["revision"], device_map="auto", low_cpu_mem_usage=True,
        dtype=torch.float16, max_memory=memory,
    )


def to_model_device(torch, model, batch):
    device = model.get_input_embeddings().weight.device
    return {key: value.to(device) for key, value in batch.items() if torch.is_tensor(value)}


def normalize_citations(answer):
    visible = "".join(char for char in answer if unicodedata.category(char) != "Cf")
    return CITATION.sub(lambda m: f"[{(m[1] or m[2]).upper()}]", visible)


def judge_text(answer):
    """The answer as the judge sees it: content only, no source markers."""
    return re.sub(r"[ \t]*\[[A-Z]\d+\]", "", normalize_citations(answer)).strip()

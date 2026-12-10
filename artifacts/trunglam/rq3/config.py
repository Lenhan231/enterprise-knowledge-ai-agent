"""RQ3 parameters, data pins and the loader for the RQ2 code that RQ3 reuses (RQ2 is imported, never edited)."""
import importlib.util
import sys
from pathlib import Path

RQ2 = Path(__file__).resolve().parent.parent / "rq2"


def rq2(name):
    """Load rq2/<name>.py. RQ2 and RQ3 share the names config/tools/evaluation, so modules are loaded by file path,
    with `config` pointing at RQ2's config while the module body runs."""
    key = "rq2_" + name.replace("/", "_")
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, RQ2 / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        mine = sys.modules.get("config")
        if name != "config":
            sys.modules["config"] = rq2("config")
        try:
            spec.loader.exec_module(module)
        finally:
            if mine:
                sys.modules["config"] = mine
        sys.modules[key] = module
    return sys.modules[key]


METHOD = "hybrid_bm25_dense_rrf30_mminilm_rerank_top5"  # RQ1 configuration chosen for RQ3
RQ1_RUN = "RQ1 v24 run d502bf3e"
SIMILARITY = "12.0000"  # the frozen RQ1 output has no per-chunk score; same constant as the ViQuAD check

# Inputs
PREDICTIONS_SHA256 = "f2db3d77467c8693356ddfdaa87868e0d991708b26c4b65092bc477e17f950f9"  # RQ1 predictions.jsonl
CORPUS_SHA256 = "4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4"  # dataset v7, 619 chunks
VALIDATION_SHA256 = "a22154752d6c54daf6f77a0f69718a44c598a46cb68f1a5bb2d8b7b051b86b5e"  # RQ2 clean validation.jsonl
METADATA_SHA256 = "f1a1f5e03156788c67fa7333b4d9a4dcde7a0b2a87d17a78e19709dd797916d7"  # its metadata

# Outputs that were published
CONTEXT_SHA256 = "020823a6c419fc085d828cf3419f67095c469a9be8aa2ff5f0b8b3b505b97b74"

# Judge case sets: folder -> (JSON indent of the published file, [(case id prefix, answer file)])
JUDGE_SETS = {
    "rq3-qwen": (0, [("r3qb", "rq3-qwen2b-base"), ("r3qs", "rq3-qwen2b-fewshot"), ("r3qf", "rq3-qwen2b-ft44")]),
    "rq3-llama": (0, [("r3lb", "rq3-llama3b-base"), ("r3ls", "rq3-llama3b-fewshot"), ("r3lf", "rq3-llama3b-ft44")]),
    "rq2-ft44": (1, [("ft44q", "rq2-gold-qwen2b-ft44"), ("ft44l", "rq2-gold-llama3b-ft44")]),
}

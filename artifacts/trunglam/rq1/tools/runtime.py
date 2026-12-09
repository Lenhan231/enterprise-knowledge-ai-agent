"""Pick the device, set seeds and make torch deterministic."""

from __future__ import annotations

import os
import random

import numpy as np
import torch

from config import SEED


def setup_inference(requested):
    cuda = torch.cuda.is_available()
    device = ("cuda" if cuda else "cpu") if requested == "auto" else requested
    if device == "cuda" and not cuda:
        raise RuntimeError("CUDA was requested and no CUDA device is available")
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    if cuda:
        torch.cuda.manual_seed_all(SEED)
    torch.set_num_threads(min(4, len(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else min(4, os.cpu_count() or 1))
    torch.use_deterministic_algorithms(True, warn_only=True)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    return {"requested_device": requested, "device": device,
            "device_name": torch.cuda.get_device_name(0) if device == "cuda" else None,
            "torch_version": str(torch.__version__), "cuda_version": torch.version.cuda,
            "dtype": "float32", "autocast": False, "tf32": False, "seed": SEED, "deterministic_warn_only": True,
            "cublas_workspace_config": os.environ["CUBLAS_WORKSPACE_CONFIG"]}

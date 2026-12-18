"""Pinned production embedding model settings."""
import os
from dotenv import load_dotenv

load_dotenv()
E5_MODEL = "intfloat/multilingual-e5-base"
E5_REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"
DEFAULT_EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", E5_MODEL)

# RQ2 student benchmarked on Zalo Legal (seed 42), downloaded into the embeddings service volume.
# Source: huggingface.co/EroEroz/zalo-legal-e5small-distill @ 755b5b81d6554db063573305655f628047dd7f30, folder s42.
E5_SMALL_LEGAL_MODEL = "/models/zalo-legal-e5small/s42"
# E5-style models: "query: " / "passage: " prefixes, L2-normalised vectors of this dimension.
E5_STYLE_MODELS = {E5_MODEL: 768, E5_SMALL_LEGAL_MODEL: 384}
# Same XLM-R sentencepiece vocabulary, so chunk windows are counted with the pinned base tokenizer.
TOKENIZER_FOR = {E5_SMALL_LEGAL_MODEL: (E5_MODEL, E5_REVISION)}

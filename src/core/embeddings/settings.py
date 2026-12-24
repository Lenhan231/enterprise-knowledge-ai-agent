"""Pinned production embedding model settings."""
import os
from dotenv import load_dotenv

load_dotenv()
E5_MODEL = "intfloat/multilingual-e5-base"
E5_REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"
DEFAULT_EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", E5_MODEL)

# RQ2 student benchmarked on Zalo Legal (seed 42). Stored vectors carry this name, so it stays although the weights
# come from the Hugging Face repository below.
E5_SMALL_LEGAL_MODEL = "/models/zalo-legal-e5small/s42"
# Models kept in one folder of a repository: name -> (repository, pinned revision, folder).
FOLDERS = {E5_SMALL_LEGAL_MODEL: ("EroEroz/zalo-legal-e5small-distill", "755b5b81d6554db063573305655f628047dd7f30", "s42")}
# The model it was trained from, so the same passages can be compared before and after training.
E5_SMALL_MODEL = "intfloat/multilingual-e5-small"
E5_SMALL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
# The teacher in RQ2 and the strongest embedding model in RQ4 and RQ5. It takes no prefix.
AITEAM_MODEL = "AITeamVN/Vietnamese_Embedding"
AITEAM_REVISION = "dea33aa1ab339f38d66ae0a40e6c40e0a9249568"
REVISIONS = {E5_MODEL: E5_REVISION, E5_SMALL_MODEL: E5_SMALL_REVISION, AITEAM_MODEL: AITEAM_REVISION}
# E5-style models: "query: " / "passage: " prefixes, L2-normalised vectors of this dimension.
E5_STYLE_MODELS = {E5_MODEL: 768, E5_SMALL_LEGAL_MODEL: 384, E5_SMALL_MODEL: 384}
# Every model served here with L2-normalised vectors, and the vector size.
DIMENSIONS = {**E5_STYLE_MODELS, AITEAM_MODEL: 1024}
# Same XLM-R sentencepiece vocabulary, so chunk windows are counted with the pinned base tokenizer.
TOKENIZER_FOR = {E5_SMALL_LEGAL_MODEL: (E5_MODEL, E5_REVISION), E5_SMALL_MODEL: (E5_MODEL, E5_REVISION),
                 AITEAM_MODEL: (E5_MODEL, E5_REVISION)}


def embedding_models() -> dict[str, str]:
    """Models an administrator may switch to, with their labels. Re-embedding resizes the vector column."""
    labels = {E5_SMALL_LEGAL_MODEL: "E5-small distilled (RQ2)", E5_SMALL_MODEL: "E5-small original",
              AITEAM_MODEL: "AITeam Vietnamese"}
    if DEFAULT_EMBEDDING_MODEL not in labels:
        return {DEFAULT_EMBEDDING_MODEL: DEFAULT_EMBEDDING_MODEL}
    return labels

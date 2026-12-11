"""Every Zalo RQ1 parameter, fixed before the run (see README.md). Imported by path from run.py (the name `config` belongs to trunglam/rq1)."""

SEED = 42
BOOTSTRAP_RESAMPLES = 2000
RRF_K = 60                  # same value as trunglam/rq1/config.py, which methods/fusion.py reads
CANDIDATE_K = 30            # rerank the top 30 of each hybrid
DENSE_BATCH_SIZE = 32
RERANK_BATCH_SIZE = 8       # frozen in trunglam methods/rerank.py; not changed here
RERANK_MAX_LENGTH = 512

# code -> model, full commit hash (README gives 8-char prefixes), prefixes, max tokens, pyvi-segmented input, leaked.
DENSE = {
    "minilm": dict(name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", revision="e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
                   qp="", dp="", max_len=512, seg=False, leaked=False),
    "e5base": dict(name="intfloat/multilingual-e5-base", revision="d128750597153bb5987e10b1c3493a34e5a4502a",
                   qp="query: ", dp="passage: ", max_len=512, seg=False, leaked=False),
    "bgem3": dict(name="BAAI/bge-m3", revision="5617a9f61b028005a4858fdac845db406aefb181",
                  qp="", dp="", max_len=512, seg=False, leaked=False),
    "aiteam": dict(name="AITeamVN/Vietnamese_Embedding", revision="dea33aa1ab339f38d66ae0a40e6c40e0a9249568",
                   qp="", dp="", max_len=512, seg=False, leaked=False),
    "bkai_seg": dict(name="bkai-foundation-models/vietnamese-bi-encoder", revision="84f9d9ada0d1a3c37557398b9ae9fcedcdf40be0",
                     qp="", dp="", max_len=256, seg=True, leaked=True),
    "bkai_raw": dict(name="bkai-foundation-models/vietnamese-bi-encoder", revision="84f9d9ada0d1a3c37557398b9ae9fcedcdf40be0",
                     qp="", dp="", max_len=256, seg=False, leaked=True),
}
RERANKERS = {
    "mminilm": dict(name="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", revision="1427fd652930e4ba29e8149678df786c240d8825"),
    "bgererank": dict(name="BAAI/bge-reranker-v2-m3", revision="953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"),
    "aiteamrr": dict(name="AITeamVN/Vietnamese_Reranker", revision="f536976248403314225d7fdfdbc87f0e9516a54e"),
}
OLD_PIPELINE = "hyb_minilm+mminilm"   # RQ1 Trung Lam pipeline; 631/788 on 2026-12-09

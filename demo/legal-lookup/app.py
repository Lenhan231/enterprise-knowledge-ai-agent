"""Demo: trợ lý tra cứu điều luật (Zalo Legal, 61.425 điều). Chạy: streamlit run demo/legal-lookup/app.py"""
import importlib.util
import json
import random
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import streamlit as st

from core import CANDIDATE_K, maxp_dense, rerank_maxp, split_windows

HERE = Path(__file__).resolve().parent
ZL = HERE.parents[1] / "artifacts/zalo-legal"
CACHE = HERE / ".cache"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


Z = _load("zconfig", ZL / "rq1/config.py")  # pinned model names + revisions of the frozen runs
RQ3_KERNEL, RQ3_DIR = "ltrngnhn/zalo-rq3-test", "7_distill-seed42-trimmed"
RQ3_FILES = ("config.json", "config_sentence_transformers.json", "model.safetensors", "modules.json",
             "sentence_bert_config.json", "tokenizer.json", "tokenizer_config.json")
RQ2_REPO, RQ2_SEED = "EroEroz/zalo-legal-e5small-distill", 42  # Huy's RQ2 checkpoints, one subfolder per seed
# label -> (code, query prefix, passage prefix); rq2 settings as RQ2 experiment G / rq4 zalo_test_2x2_3seed.py rq2_pool
EMBEDDERS = {
    "AITeamVN/Vietnamese_Embedding (công khai, 568M, không fine-tune)": ("aiteam", "", ""),
    "Embedding RQ2 của Huy: e5-small fine-tune + chưng cất (118M, seed 42)": ("rq2", "query: ", "passage: "),
}
# params and FP16 weight size, from rq2/README.md (AITeamVN 1.083 MB, e5-small 224 MB) and rq3/README.md (trimmed 25,1M, ~96 MB fp32)
MB = {"aiteam": 1083, "rq2": 224, "aiteamrr": 1100, "rq3": 48, None: 0}  # FP16 weights; rq3 ~96 MB as FP32 file
PARAMS = {"aiteam": "568M", "rq2": "118M", "aiteamrr": "568M", "rq3": "25,1M", None: "0"}
SIZE = {k: f"{PARAMS[k]} tham số · ~" + f"{MB[k]:,}".replace(",", ".") + " MB" if k else "–" for k in MB}
RERANKERS = {
    "AITeamVN/Vietnamese_Reranker MaxP (công khai, 568M, cấu hình đã chọn)": "aiteamrr",
    "Reranker RQ3 của nhóm, chưng cất MaxP (25M, nhanh)": "rq3",
    "Không xếp lại (chỉ embedding)": None,
}


def device():
    import torch
    return "cuda" if torch.cuda.is_available() else "cpu"


@st.cache_resource(show_spinner="Đang tải kho Zalo Legal (lần đầu)…")
def load_data():
    data = CACHE / "zalo"
    if not (data / "corpus.jsonl").exists():
        zalo = _load("zalo", ZL.parent / "trunglam/rq1/tools/zalo.py")
        from huggingface_hub import snapshot_download
        src = snapshot_download(zalo.REPO, repo_type="dataset", revision=zalo.REVISION, allow_patterns=list(zalo.FILES))
        zalo.convert(Path(src), data)
    read = lambda f: [json.loads(x) for x in (data / f).read_text(encoding="utf-8").splitlines() if x]
    docs, queries = read("corpus.jsonl"), read("queries.jsonl")
    gold = {}
    for line in (data / "qrels.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        q, d, _ = line.split("\t"); gold.setdefault(q, set()).add(d)
    return docs, queries, gold


@st.cache_resource(show_spinner="Đang nạp embedding…")
def load_embedder(code):
    from sentence_transformers import SentenceTransformer
    dev = device()
    if code == "aiteam":
        pin = Z.DENSE["aiteam"]; m = SentenceTransformer(pin["name"], revision=pin["revision"], device=dev)
    else:
        from huggingface_hub import snapshot_download
        m = SentenceTransformer(f"{snapshot_download(RQ2_REPO, allow_patterns=[f's{RQ2_SEED}/*'])}/s{RQ2_SEED}", device=dev)
    if dev == "cuda":
        m.half()
    m.max_seq_length = 512
    return m


@st.cache_resource(show_spinner=False)
def load_index(_m, code, dp, n_docs):
    """Window vectors of the whole corpus; built once (GPU ~15–30 phút, CPU vài giờ), then read from .cache."""
    f = CACHE / f"{code}-maxp.npz"
    if f.exists():
        z = np.load(f)
        return z["vecs"], z["owner"]
    docs = load_data()[0]
    size = 512 - 2 - len(_m.tokenizer(dp, add_special_tokens=False)["input_ids"])  # 510 for aiteam
    wins, owner = split_windows([d["text"] for d in docs], _m.tokenizer, size)
    wins = [dp + w for w in wins]
    bar, parts, step = st.progress(0.0, text=f"Lần đầu: mã hoá {len(wins):,} cửa sổ của {n_docs:,} điều luật…"), [], 2048
    for i in range(0, len(wins), step):
        parts.append(_m.encode(wins[i:i + step], batch_size=32, normalize_embeddings=True, convert_to_numpy=True).astype(np.float16))
        bar.progress(min(1.0, (i + step) / len(wins)), text=f"Đang mã hoá {min(i + step, len(wins)):,}/{len(wins):,} cửa sổ…")
    bar.empty()
    vecs = np.concatenate(parts)
    CACHE.mkdir(exist_ok=True); np.savez(f, vecs=vecs, owner=owner)
    return vecs, owner


@st.cache_resource(show_spinner="Đang nạp reranker…")
def load_reranker(code):
    import torch
    from sentence_transformers import CrossEncoder
    dev = device(); kw = dict(max_length=Z.RERANK_MAX_LENGTH, device=dev, activation_fn=torch.nn.Identity())
    if code == "aiteamrr":
        pin = Z.RERANKERS["aiteamrr"]; ce = CrossEncoder(pin["name"], revision=pin["revision"], **kw)
    else:
        import kagglehub
        out = CACHE / RQ3_DIR
        for f in RQ3_FILES:
            if not (out / f).exists():
                kagglehub.notebook_output_download(RQ3_KERNEL, path=f"{RQ3_DIR}/{f}", output_dir=str(CACHE))  # keeps the RQ3_DIR subfolder
        ce = CrossEncoder(str(out), **kw)
    ce.model.eval()
    if dev == "cuda":
        ce.model.half()
    return ce


def search(query, emb_label, rr_code, top_k):
    code, qp, dp = EMBEDDERS[emb_label]
    docs = load_data()[0]; m = load_embedder(code); vecs, owner = load_index(m, code, dp, len(docs))
    t0 = perf_counter()
    qv = m.encode([qp + query], normalize_embeddings=True, convert_to_numpy=True)[0].astype(np.float16)
    dense = maxp_dense(vecs, owner, len(docs), qv).astype(np.float32)
    cand = np.argsort(-dense, kind="stable")[:CANDIDATE_K]
    t1 = perf_counter()
    rr = None
    if rr_code:
        rr = rerank_maxp(load_reranker(rr_code), query, [docs[i]["text"] for i in cand], Z.RERANK_MAX_LENGTH)
        cand = [cand[j] for j in sorted(range(len(cand)), key=lambda j: (-rr[j], j))]
        rr = sorted(rr, reverse=True)
    t2 = perf_counter()
    rows = [dict(doc=docs[i], dense=float(dense[i]), rerank=None if rr is None else rr[r]) for r, i in enumerate(cand[:top_k])]
    return rows, (t1 - t0) * 1000, (t2 - t1) * 1000


def cite(doc):
    """'59/2015/qh13+12' -> 'Văn bản 59/2015/QH13, Điều 12'."""
    page, _, art = doc["_id"].partition("+")
    return f"Văn bản {page.upper()}, Điều {art}" if art else doc["_id"]


st.set_page_config(page_title="Tra cứu điều luật", page_icon="⚖️", layout="wide")
st.title("⚖️ Trợ lý tra cứu điều luật")
st.caption("Nhập câu hỏi pháp lý bằng tiếng Việt; hệ thống tìm các điều luật liên quan nhất trong kho Zalo Legal "
           "(61.425 điều, 3.271 văn bản). Kết quả chỉ để tham khảo, không thay thế tư vấn pháp lý.")

with st.sidebar:
    st.header("Cấu hình")
    emb_label = st.radio("Embedding (truy hồi top 30)", list(EMBEDDERS))
    rr_label = st.radio("Bộ xếp lại (reranker)", list(RERANKERS))
    top_k = st.slider("Số điều luật hiển thị", 1, 10, 5)
    st.markdown("**Hai embedding:** `AITeamVN/Vietnamese_Embedding` là model công khai của AITeamVN, dùng nguyên bản. "
                f"Embedding RQ2 của Huy là `{RQ2_REPO}` (seed {RQ2_SEED}): e5-small của nhóm, fine-tune trên train Zalo và chưng cất từ AITeamVN, nhỏ hơn khoảng 4,8 lần. "
                "Dense riêng trên 788 câu test Zalo (MaxP), nDCG@10: AITeamVN 0,854, RQ2 0,786.")
    st.markdown(f"**Pipeline:** embedding đã chọn đọc hết điều (MaxP, cửa sổ 510 token) → lấy top {CANDIDATE_K} → reranker MaxP → top {top_k}.")
    st.markdown("Với embedding AITeamVN, trên 788 câu test Zalo: nDCG@10 **0,887** với reranker AITeamVN MaxP; 0,857 với RQ3 (trung bình 3 seed); 0,854 không xếp lại.")
    st.markdown("**Kích thước mô hình** (trọng số FP16)")
    st.table([{"Mô hình": "Embedding AITeamVN", "Kích thước": SIZE["aiteam"]},
              {"Mô hình": "Embedding RQ2 (Huy)", "Kích thước": SIZE["rq2"]},
              {"Mô hình": "Reranker AITeamVN", "Kích thước": SIZE["aiteamrr"]},
              {"Mô hình": "Reranker RQ3", "Kích thước": SIZE["rq3"]}])
    st.caption(f"Thiết bị: {device()}")

docs, queries, gold = load_data()
if "q" not in st.session_state:
    st.session_state.q = ""
if st.button("🎲 Lấy một câu hỏi mẫu từ tập test Zalo"):
    st.session_state.q = random.choice(queries)["text"]
query = st.text_area("Câu hỏi", key="q", height=80, placeholder="Ví dụ: Người lao động được nghỉ phép năm bao nhiêu ngày?")
tab_one, tab_cmp, tab_corpus = st.tabs(["🔎 Tra cứu", "⚖️ So sánh cấu hình", "📚 Kho điều luật"])

SHORT_EMB = {lbl: ("AITeamVN" if c == "aiteam" else "RQ2 Huy") for lbl, (c, _, _) in EMBEDDERS.items()}
SHORT_RR = {lbl: {"aiteamrr": "+ rerank AITeamVN", "rq3": "+ rerank RQ3", None: "không rerank"}[c] for lbl, c in RERANKERS.items()}
CONFIGS = {f"{SHORT_EMB[e]} {SHORT_RR[r]}": (e, r) for e in EMBEDDERS for r in RERANKERS}


def labels_of(text):
    qid = next((q["query_id"] for q in queries if q["text"] == text), None)
    return gold.get(qid, set())


def show_rows(rows, labels, expand_first=True):
    for r, row in enumerate(rows, 1):
        d = row["doc"]
        mark = " ✅ khớp nhãn" if d["_id"] in labels else ""
        score = f"điểm embedding {row['dense']:.3f}" + ("" if row["rerank"] is None else f" · điểm reranker {row['rerank']:.2f}")
        with st.expander(f"**#{r} · {cite(d)}**{mark} — {d['title'][:120]}", expanded=expand_first and r == 1):
            st.caption(f"Mã: `{d['_id']}` · {score}")
            st.write(d["text"])


def ndcg10(ranked, labels):
    dcg = sum(1 / np.log2(r + 2) for r, d in enumerate(ranked[:10]) if d in labels)
    return dcg / sum(1 / np.log2(r + 2) for r in range(min(len(labels), 10)))


with tab_one:
    if st.button("Tra cứu", type="primary") and query.strip():
        rows, ms_dense, ms_rr = search(query.strip(), emb_label, RERANKERS[rr_label], top_k)
        labels = labels_of(query.strip())
        st.caption(f"Embedding: {emb_label} ({SIZE[EMBEDDERS[emb_label][0]]}) · Reranker: {rr_label} ({SIZE[RERANKERS[rr_label]]})")
        st.caption(f"Truy hồi: {ms_dense:.0f} ms · Xếp lại: {ms_rr:.0f} ms" + (f" · Câu này có trong tập test Zalo, nhãn đúng: {', '.join(sorted(labels))}" if labels else ""))
        show_rows(rows, labels)

with tab_cmp:
    st.markdown("Chạy cùng một câu hỏi qua nhiều cấu hình, mỗi cấu hình một cột. Embedding và reranker ghi rõ ở đầu cột.")
    picked = st.multiselect("Cấu hình", list(CONFIGS), default=[k for k in CONFIGS if "rerank AITeamVN" in k or k == "AITeamVN không rerank"])
    if st.button("So sánh câu hỏi này", type="primary") and query.strip() and picked:
        labels = labels_of(query.strip())
        if labels:
            st.caption(f"Nhãn đúng (tập test Zalo): {', '.join(sorted(labels))}")
        for name, col in zip(picked, st.columns(len(picked))):
            e, r = CONFIGS[name]
            rows, ms_dense, ms_rr = search(query.strip(), e, RERANKERS[r], top_k)
            with col:
                st.subheader(name)
                st.caption(f"{e} ({SIZE[EMBEDDERS[e][0]]})  \n{r} ({SIZE[RERANKERS[r]]})  \nTruy hồi {ms_dense:.0f} ms · Xếp lại {ms_rr:.0f} ms")
                show_rows(rows, labels, expand_first=False)

    st.divider()
    st.markdown("**Chấm nhanh trên một mẫu câu test Zalo.** Số này chỉ để minh hoạ trên máy; số chính thức của báo cáo là trên đủ 788 câu (thư mục `artifacts/zalo-legal`).")
    n = st.slider("Số câu hỏi mẫu (chọn ngẫu nhiên, seed 0)", 10, 100, 30, step=10)
    if st.button("Chấm các cấu hình đã chọn") and picked:
        n = min(n, len(queries)); sample = random.Random(0).sample(queries, n)
        table, bar = [], st.progress(0.0)
        for k, name in enumerate(picked):
            e, r = CONFIGS[name]
            nd, fe, h1, ms = [], [], [], []
            for q in sample:
                rows, a, b = search(q["text"], e, RERANKERS[r], 10)
                ranked, labels = [row["doc"]["_id"] for row in rows], gold[q["query_id"]]
                nd.append(ndcg10(ranked, labels)); fe.append(labels <= set(ranked[:5])); h1.append(ranked[0] in labels); ms.append(a + b)
            table.append({"Cấu hình": name, "Tổng kích thước (MB, FP16)": MB[EMBEDDERS[e][0]] + MB[RERANKERS[r]], "nDCG@10": round(float(np.mean(nd)), 3), "FE@5 (đủ điều đúng trong top 5)": f"{sum(fe)}/{n} ({sum(fe) / n:.0%})",
                          "Hit@1": round(float(np.mean(h1)), 3), "ms/câu (trung vị)": round(float(np.median(ms)))})
            bar.progress((k + 1) / len(picked), text=f"Xong {name}")
        bar.empty()
        st.dataframe(table, hide_index=True, width="stretch")

with tab_corpus:
    pages = sorted({d["_id"].partition("+")[0] for d in docs})
    vn = lambda x: f"{x:,}".replace(",", ".")
    st.markdown(f"Kho Zalo Legal (GreenNode, revision ghim trong `trunglam/rq1/tools/zalo.py`): **{vn(len(docs))} điều** thuộc **{vn(len(pages))} văn bản**. "
                f"Tập test có {vn(len(queries))} câu hỏi gắn nhãn.")
    c1, c2 = st.columns([2, 1])
    needle = c1.text_input("Lọc theo chữ (mã, tiêu đề hoặc nội dung)", placeholder="Ví dụ: nghỉ hằng năm")
    page = c2.selectbox("Văn bản", ["(tất cả)"] + pages)
    hits = [d for d in docs if (page == "(tất cả)" or d["_id"].partition("+")[0] == page)
            and (not needle or needle.lower() in d["text"].lower() or needle.lower() in d["_id"])]
    st.caption(f"{len(hits):,} điều khớp".replace(",", ".") + (" · hiện 1.000 điều đầu" if len(hits) > 1000 else ""))
    st.dataframe([{"Mã": d["_id"], "Trích dẫn": cite(d), "Tiêu đề": d["title"], "Số ký tự": len(d["text"])} for d in hits[:1000]],
                 hide_index=True, width="stretch")
    if hits:
        pick = st.selectbox("Đọc toàn văn", hits[:1000], format_func=lambda d: f"{cite(d)} — {d['title'][:100]}")
        st.write(pick["text"])

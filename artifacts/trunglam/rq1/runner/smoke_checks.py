"""Exercise the expanded runner on synthetic data."""

from __future__ import annotations

import json
import math

import retrieval
from config import (
    HYBRID_RERANK_CANDIDATE_K, HYBRID_RERANK_METHOD, METHODS, RERANKER_BATCH_SIZE,
    RERANKER_CANDIDATE_K, RERANKER_METHOD, TOP_K,
)
from report import compare_cpu_reference, diagnose_merged, method_latency_ms_per_query, render_v2_report
from retrieval import rerank_hybrid_top30, rerank_tfidf_top20, three_way_rrf
from scoring import mcnemar_holm, score_merged, shared_tie_metrics, summarize_merged, summarize_split


class SyntheticEncoder:
    """Deterministic fixture that exercises the pinned encoder probe contract."""

    def encode(self, sentences, *, normalize_embeddings, convert_to_numpy, show_progress_bar):
        assert len(sentences) == 1 and normalize_embeddings and convert_to_numpy and not show_progress_bar
        import numpy as np

        return np.asarray([[0.25, -0.5, 0.75]], dtype=np.float32)


class SyntheticCrossEncoder:
    """Deterministic fixture that exercises candidate scoring without loading a model."""

    def predict(self, pairs, *, batch_size, show_progress_bar, convert_to_numpy):
        assert batch_size == RERANKER_BATCH_SIZE and not show_progress_bar and convert_to_numpy
        return [2.0 if text.endswith("passage 02") else 1.0 if text.endswith("passage 17") else 0.0
                for _, text in pairs]


def smoke_merged_scoring():
    qid = "SYN-Q-01"
    chunk_ids = [f"SYN-C{i:02d}" for i in range(21)]
    a, b, c = chunk_ids[:3]
    ranked = {method: {qid: chunk_ids} for method in METHODS}
    # Move both possible second chunks beyond top 5 but keep them in the TF-IDF top-20.
    ranked[RERANKER_METHOD] = {qid: [a, *chunk_ids[3:8], b, c, *chunk_ids[8:]]}
    scores = {method: {qid: {chunk: float(len(chunk_ids) - i) for i, chunk in enumerate(rows[qid])}}
              for method, rows in ranked.items()}
    data = {"queries": [{"query_id": qid, "source_set": "v5", "evidence_size": 2}],
            "docs": [{"_id": chunk, "text": "synthetic passage"} for chunk in chunk_ids],
            "qrels": {qid: {a, b, c}}, "evidence": {qid: [{a, b}, {a, c}]}}
    rows = score_merged(data, ranked, scores, "SYNTHETIC")
    summary = summarize_merged(rows, {"all": [qid]})["all"]
    assert summary[0]["full_evidence@5"] == 1 and summary[0]["ci95"]["full_evidence@5"] == [1, 1]
    reranker = next(row for row in rows if row["method"] == RERANKER_METHOD)
    assert (reranker["metrics"]["full_evidence@5"], reranker["metrics"]["recall@5"],
            reranker["metrics"]["hit@1"]) == (0.0, 1 / 3, 1.0)
    diagnostics, counts = diagnose_merged(data, rows, ranked, scores)
    detail = next(row for row in diagnostics if row["method"] == RERANKER_METHOD)
    assert detail["candidate_contains_sufficient_bundle"] and detail["first_missing_gold_rank"] == 7
    assert detail["gold_chunks"][b]["first_stage_rank"] == 2 and detail["gold_chunks"][b]["reranker_rank"] == 7
    assert counts["v5"][RERANKER_METHOD]["2"]["gold_demoted_by_reranker"] == 1
    comparisons = mcnemar_holm(rows, [qid])
    assert len(comparisons) == 21 and all(row["p_exact"] == row["p_holm"] == 1 for row in comparisons)
    reference = {(qid, method): {"top5_chunk_ids": chunk_ids[:TOP_K], "full_evidence@5": 1} for method in METHODS}
    drift = compare_cpu_reference(rows, reference, {"run_id": "synthetic"})
    assert len(drift["changes"]) == 1 and drift["changes"][0]["full_evidence_flipped"]


def run_smoke() -> None:
    retrieval.probe_encoder(SyntheticEncoder())
    retrieval.probe_reranker(SyntheticCrossEncoder())
    qids = ["SYN-Q-01"]
    bm25 = {qids[0]: ["SYN-C02", "SYN-C01", "SYN-C03"]}
    tfidf = {qids[0]: ["SYN-C01", "SYN-C03", "SYN-C02"]}
    dense = {qids[0]: ["SYN-C03", "SYN-C01", "SYN-C02"]}
    ranking, _ = three_way_rrf(
        bm25, {qids[0]: 2}, tfidf, {qids[0]: 2}, dense, qids,
    )
    if len(ranking[qids[0]]) != 3 or set(ranking[qids[0]]) != {"SYN-C01", "SYN-C02", "SYN-C03"}:
        raise ValueError("synthetic three-way RRF smoke failed")
    docs = [{"_id": f"SYN-C{index:02d}", "text": f"synthetic query passage {index:02d}"}
            for index in range(22)]
    queries = [{"query_id": "SYN-Q-01", "text": "synthetic query"}]
    tfidf, _, _, _ = retrieval.tfidf_rank(docs, queries)
    evidence = {"SYN-Q-01": [{"SYN-C02", "SYN-C17"}]}
    reranked, pools, candidate_ok, _ = rerank_tfidf_top20(
        tfidf, docs, queries, evidence, SyntheticCrossEncoder(),
    )
    if len(pools["SYN-Q-01"]) != RERANKER_CANDIDATE_K or candidate_ok["SYN-Q-01"] != 1.0:
        raise ValueError("synthetic reranker candidate-pool smoke failed")
    if reranked["SYN-Q-01"][0] != "SYN-C02" or not evidence["SYN-Q-01"][0] <= set(reranked["SYN-Q-01"][:TOP_K]):
        raise ValueError("synthetic reranker ranking smoke failed")
    hybrid_docs = [{"_id": f"SYN-H{index:02d}", "text": f"synthetic hybrid passage {index:02d}"}
                   for index in range(40)]
    hybrid_ids = [row["_id"] for row in hybrid_docs]
    hybrid_bm25 = {"SYN-Q-01": hybrid_ids[::-1]}
    hybrid_dense = {"SYN-Q-01": hybrid_ids[::2] + hybrid_ids[1::2]}
    hybrid_rrf, _ = retrieval.rrf_rank(hybrid_bm25, {"SYN-Q-01": 10}, hybrid_dense, ["SYN-Q-01"])
    hybrid_pool_expected = hybrid_rrf["SYN-Q-01"][:HYBRID_RERANK_CANDIDATE_K]
    # SYN-H02 (synthetic score 2.0) is inside the RRF top-30; SYN-H17 (score 1.0) is ranked
    # outside it and must not be promoted, and all other candidates tie at 0.0 in RRF order.
    if "SYN-H02" not in hybrid_pool_expected or "SYN-H17" in hybrid_pool_expected:
        raise ValueError("synthetic hybrid RRF fixture no longer exercises in/out-of-pool candidates")
    hybrid_reranked, hybrid_pools, hybrid_candidate_ok, _, hybrid_scores = rerank_hybrid_top30(
        hybrid_rrf, hybrid_docs, queries, {"SYN-Q-01": [{"SYN-H02", "SYN-H17"}, {"SYN-H02", "SYN-H00"}]},
        SyntheticCrossEncoder(), include_scores=True,
    )
    _, _, hybrid_candidate_missing, _ = rerank_hybrid_top30(
        hybrid_rrf, hybrid_docs, queries, {"SYN-Q-01": [{"SYN-H02", "SYN-H17"}]}, SyntheticCrossEncoder(),
    )
    hybrid_top = hybrid_reranked["SYN-Q-01"]
    if (hybrid_pools["SYN-Q-01"] != hybrid_pool_expected or len(hybrid_pools["SYN-Q-01"]) != HYBRID_RERANK_CANDIDATE_K
            or hybrid_candidate_ok["SYN-Q-01"] != 1.0 or hybrid_candidate_missing["SYN-Q-01"] != 0.0
            or hybrid_top[0] != "SYN-H02"
            or hybrid_top[1:HYBRID_RERANK_CANDIDATE_K] != [c for c in hybrid_pool_expected if c != "SYN-H02"]
            or hybrid_top[HYBRID_RERANK_CANDIDATE_K:] != hybrid_rrf["SYN-Q-01"][HYBRID_RERANK_CANDIDATE_K:]
            or set(hybrid_scores["SYN-Q-01"]) != set(hybrid_pool_expected)):
        raise ValueError("synthetic hybrid RRF top-30 reranker smoke failed")
    hybrid_smoke_pools = {"SYN-Q-01": pools["SYN-Q-01"][:]}
    hybrid_smoke_ok = {"SYN-Q-01": 0.0}
    synthetic_data = {
        "split_queries": {"dev": [{"query_id": "SYN-Q-01", "group_id": "SYN-G-01",
                                     "evidence_pattern": "multi_chunk",
                                     "sufficient_evidence_sets": [sorted(evidence["SYN-Q-01"])],
                                     "qrel_chunk_ids": sorted(evidence["SYN-Q-01"][0])}], "test": []},
        "evidence": evidence,
        "qrels": {"SYN-Q-01": evidence["SYN-Q-01"][0]},
    }
    synthetic_summaries, synthetic_predictions = summarize_split(
        {method: reranked for method in METHODS}, synthetic_data, "dev", pools, candidate_ok,
        hybrid_candidate_pools=hybrid_smoke_pools, hybrid_candidate_sufficiency=hybrid_smoke_ok,
    )
    candidate_metric = synthetic_summaries[RERANKER_METHOD]["all"]["candidate_full_evidence@20"]
    if candidate_metric != 1.0:
        raise ValueError("synthetic candidate sufficiency metric smoke failed")
    hybrid_prediction = next(row for row in synthetic_predictions if row["method"] == HYBRID_RERANK_METHOD)
    if (synthetic_summaries[HYBRID_RERANK_METHOD]["all"]["candidate_full_evidence@30"] != 0.0
            or hybrid_prediction["candidate_full_evidence@30"] != 0.0
            or "candidate_top30_chunk_ids" not in hybrid_prediction
            or any("candidate_full_evidence@30" in synthetic_summaries[m]["all"] for m in METHODS[:-1])):
        raise ValueError("synthetic hybrid candidate sufficiency summary smoke failed")
    synthetic_latency = method_latency_ms_per_query({
        "bm25": 1.0, "tfidf": 2.0, "dense": 3.0, "hybrid_fusion": 0.1,
        "three_way_fusion": 0.2, "cross_encoder_rerank": 0.5, "hybrid_cross_encoder_rerank": 0.7,
    }, 1)
    if synthetic_latency[RERANKER_METHOD] != 2500.0 or synthetic_latency[HYBRID_RERANK_METHOD] != 4800.0:
        raise ValueError("synthetic reranker latency aggregation smoke failed")
    tie_metrics = shared_tie_metrics(["SYN-C01", "SYN-C02", "SYN-C03"],
                                     {"SYN-C01": 1.0, "SYN-C02": 1.0, "SYN-C03": 0.5},
                                     {"SYN-C02"}, [{"SYN-C02"}])
    if not math.isclose(tie_metrics["mrr@5"], 2.0 / 3.0):
        raise ValueError("synthetic exact-score shared-rank smoke failed")
    fake_counts = [3, 3, 2, 1, 1, 0, 0]
    fake_rows = [{"method": method, "benchmark_n": 7, "full_evidence_questions": count,
                  "full_evidence@5_display": f"{count} / 7 ({100.0 * count / 7:.2f}%)",
                  "full_evidence@5": count / 7, "recall@5": 0.6, "mrr@5": 0.4,
                  "ndcg@5": 0.45 + index / 100, "latency_ms_per_query": 1.0}
                 for index, (method, count) in enumerate(zip(METHODS, fake_counts))]
    fake_rows[1]["ndcg@5"] += 0.01
    fake_ranks = [1 + sum(other["full_evidence_questions"] > row["full_evidence_questions"] for other in fake_rows)
                  for row in fake_rows]
    fake_ids, hold_ids = {f"SYN-Q-{i:03d}" for i in range(7)}, {"SYN-HOLD-1", "SYN-HOLD-2", "SYN-HOLD-3", "SYN-HOLD-4"}
    for row, rank in zip(fake_rows, fake_ranks): row["rank"] = rank
    fake_report = render_v2_report(fake_rows, METHODS[0], "SYNTHETIC-RUN")
    if len(fake_rows) != len(METHODS) or fake_ranks[0] != fake_ranks[1] or fake_ranks[1] == fake_ranks[2] or fake_ranks[-1] != fake_ranks[-2] or fake_ids & hold_ids or len([line for line in fake_report if line.startswith("| ")]) != len(METHODS) + 1 or "3 / 7 (42.86%)" not in fake_report[10]:
        raise ValueError("synthetic seven-row shared-rank/exclusion report smoke failed")
    smoke_merged_scoring()
    print(json.dumps({"status": "smoke_ok", "methods": METHODS,
                      "synthetic_candidate_k": len(pools["SYN-Q-01"]), "synthetic_top_k": TOP_K,
                      "synthetic_candidate_full_evidence@20": candidate_metric,
                      "synthetic_hybrid_candidate_k": len(hybrid_pools["SYN-Q-01"]),
                      "synthetic_hybrid_candidate_full_evidence@30": hybrid_candidate_ok["SYN-Q-01"],
                      "synthetic_primary_report_rows": len(fake_rows), "synthetic_full_evidence_k": fake_rows[0]["full_evidence_questions"], "synthetic_denominator": fake_rows[0]["benchmark_n"], "synthetic_shared_tie_rank": fake_ranks[0],
                      "synthetic_overlay_holds_scored": len(fake_ids & hold_ids),
                      "source_data_loaded": False}), flush=True)

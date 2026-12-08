"""Load benchmark rows, qrels, sufficient evidence and the CPU reference."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from config import METHODS, TOP_K
from package import (
    MERGED_PACKAGE_ID, MULTICHUNK, MULTICHUNK_FILES, MULTICHUNK_MANIFEST_SHA256,
    PROVENANCE_PACKAGES, read_jsonl, read_tsv, safe_file, sha256,
)
from scoring import query_strata


CPU_REFERENCE_FILE = "v5_cpu_reference.jsonl"
CPU_PREDICTIONS_SHA256 = "1d4d24f4385d070d13231cdc18c598e76af472e457995b7eb0bdf4f29b95426b"


def load_multichunk(root: Path, v5: dict[str, Any]) -> dict[str, Any]:
    folder = root / MULTICHUNK
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("missing or unsafe v6r5 supplemental directory")
    entries = {path.name: path for path in folder.iterdir()}
    if (set(entries) != MULTICHUNK_FILES | {"manifest.json", "SHA256SUMS"}
            or any(path.is_symlink() or not path.is_file() for path in entries.values())):
        raise ValueError("unexpected v6r5 supplemental file inventory")
    manifest_hash = sha256(entries["manifest.json"])
    if manifest_hash != MULTICHUNK_MANIFEST_SHA256:
        raise ValueError("v6r5 manifest SHA-256 mismatch")
    manifest = json.loads(entries["manifest.json"].read_text(encoding="utf-8"))
    data_hashes = {row["path"]: row["sha256"] for row in manifest["files"] if row["path"] in MULTICHUNK_FILES}
    file_hashes = {name: sha256(entries[name]) for name in sorted(MULTICHUNK_FILES)}
    if file_hashes != data_hashes:
        raise ValueError("v6r5 file hashes differ from the pinned manifest")
    file_hashes["manifest.json"] = manifest_hash
    checksums = entries["SHA256SUMS"].read_text(encoding="utf-8").splitlines()
    if sorted(checksums) != sorted(f"{digest}  {name}" for name, digest in file_hashes.items()):
        raise ValueError("v6r5 SHA256SUMS differs from the supplemental file inventory")
    file_hashes["SHA256SUMS"] = sha256(entries["SHA256SUMS"])

    queries = read_jsonl(entries["queries.jsonl"])
    query_ids = {row["query_id"] for row in queries}
    qrel_rows = read_tsv(entries["qrels.tsv"])
    qrels: dict[str, set[str]] = {}
    for row in qrel_rows:
        qid, chunk_id = row["query_id"], row["corpus_id"]
        if int(row["score"]) <= 0 or chunk_id not in v5["corpus_by_id"] or chunk_id in qrels.get(qid, ()):
            raise ValueError("v6r5 qrels contain a duplicate, non-positive, or unknown chunk link")
        qrels.setdefault(qid, set()).add(chunk_id)
    bundle_rows = read_jsonl(entries["evidence_bundles.jsonl"])
    evidence = {}
    for row in bundle_rows:
        qid = row["query_id"]
        bundles = [set(bundle) for bundle in row["sufficient_evidence_sets"]]
        if qid in evidence or not bundles or any(not bundle for bundle in bundles) or set.union(*bundles) != qrels.get(qid):
            raise ValueError("v6r5 evidence bundles differ from the unique query IDs or shared-corpus qrels")
        evidence[qid] = bundles
    counts = manifest["counts"]
    if (len(query_ids) != len(queries) or len(queries) != counts["queries"]
            or len(qrel_rows) != counts["qrels"] or len(evidence) != counts["bundle_records"]
            or query_ids != qrels.keys() or query_ids != evidence.keys() or query_ids & v5["query_by_id"].keys()):
        raise ValueError("v6r5 query, qrel, and bundle populations do not match the pinned counts")
    evidence_sizes = {qid: min(map(len, bundles)) for qid, bundles in evidence.items()}
    size_counts = Counter(str(size) for size in evidence_sizes.values())
    if size_counts != counts["evidence_size_distribution"] or sum(map(len, evidence.values())) != counts["sufficient_evidence_sets"]:
        raise ValueError("v6r5 evidence size or sufficient set counts differ from the pinned manifest")
    return {"queries": queries, "qrels": qrels, "evidence": evidence, "evidence_sizes": evidence_sizes,
            "integrity": {"manifest_sha256": manifest_hash, "file_sha256": file_hashes,
                          "scored_questions": len(queries), "qrel_pairs": len(qrel_rows),
                          "evidence_bundles": len(evidence), "evidence_size_distribution": dict(size_counts)}}


def load_and_validate_v3(package: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    root: Path = package["root"]
    required = {"corpus.jsonl", "queries.jsonl", "qrels.tsv", "evidence_bundles.jsonl", "chunks_manifest.json", "release.json"}
    package_id = package["manifest"].get("package_id")
    merged = package_id == MERGED_PACKAGE_ID
    if merged:
        required.add(CPU_REFERENCE_FILE)
    if package_id in PROVENANCE_PACKAGES:
        prefix = "" if package["release"]["version"] == 4 else "source_text/"
        allowed = required | {prefix + "source_text_index.json"} | {
            name for name in package["listed_files"] if name.startswith(prefix + "page-tl-") and name.endswith(".txt")
        }
    else:
        allowed = required | {"source_html.zip"}
    if not required <= package["listed_files"] or package["listed_files"] - allowed:
        raise ValueError("v3 package must contain the six clean RQ1 files and may include only source_html.zip provenance")
    files = {name: safe_file(root, name) for name in required}
    manifest = package["manifest"]
    snapshot = manifest.get("source_snapshot", {})
    # The merged package declares its own counts; the files below must agree with that pinned manifest.
    query_count, qrel_count = (snapshot.get("questions"), snapshot.get("qrel_rows")) if merged else (346, 432)
    page_count, chunk_count = snapshot.get("documents"), snapshot.get("chunks")
    expected_snapshot = {
        "documents": page_count, "chunks": chunk_count, "questions": query_count, "qrel_rows": qrel_count,
        "corpus_sha256": matrix["snapshot"]["corpus_sha256"],
        "chunks_manifest_sha256": matrix["snapshot"]["chunks_manifest_sha256"],
    }
    if not merged:
        expected_snapshot["qrels_sha256"] = matrix["snapshot"]["qrels_sha256"]
    if any(snapshot.get(key) != value for key, value in expected_snapshot.items()):
        raise ValueError("v3 source snapshot differs from the frozen corpus/label benchmark")
    queries = read_jsonl(files["queries.jsonl"])
    docs = read_jsonl(files["corpus.jsonl"])
    qrel_rows = read_tsv(files["qrels.tsv"])
    bundle_rows = read_jsonl(files["evidence_bundles.jsonl"])
    chunks_manifest = json.loads(files["chunks_manifest.json"].read_text(encoding="utf-8"))
    query_by_id = {row.get("query_id"): row for row in queries}
    corpus_ids = [row.get("_id") for row in docs]
    corpus_id_set = set(corpus_ids)
    if len(queries) != query_count or len(query_by_id) != query_count or None in query_by_id:
        raise ValueError("clean package must contain the declared number of unique scored query IDs")
    query_fields = {"query_id", "text", "source_set", "evidence_size"} if merged else {"query_id", "text"}
    if any(set(row) != query_fields or not isinstance(row.get("text"), str) or not row["text"] for row in queries):
        raise ValueError("clean query schema differs from the expected fields")
    corpus_page_ids = {r.get("metadata", {}).get("source_page_id") for r in docs}
    if len(docs) != chunk_count or len(corpus_id_set) != chunk_count or len(corpus_page_ids) != page_count:
        raise ValueError("v3 corpus dimensions differ from the pinned manifest")
    if package_id == "trunglam-rq1-kaggle-private-v3" and package.get("source_html_ids") != corpus_page_ids:
        raise ValueError("source HTML provenance IDs differ from frozen corpus page IDs")
    if package_id in PROVENANCE_PACKAGES and package.get("source_text_ids") != corpus_page_ids:
        raise ValueError("normalized source text provenance IDs differ from frozen corpus page IDs")
    if sha256(files["corpus.jsonl"]) != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("v3 corpus differs from the frozen corpus hash")
    if chunks_manifest.get("documents") != page_count or chunks_manifest.get("chunks") != chunk_count or chunks_manifest.get("corpus_sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("v3 chunks manifest dimensions or corpus hash mismatch")
    if sha256(files["chunks_manifest.json"]) != matrix["snapshot"]["chunks_manifest_sha256"]:
        raise ValueError("v3 chunks manifest differs from the frozen snapshot")
    chunking = {(r["metadata"].get("chunk_strategy"), r["metadata"].get("chunk_size_chars"), r["metadata"].get("chunk_overlap_chars")) for r in docs}
    if chunking != {("sentence", 600, 0)}:
        raise ValueError("v3 chunker differs from the frozen RQ1 snapshot")
    if not merged and sha256(files["qrels.tsv"]) != matrix["snapshot"]["qrels_sha256"]:
        raise ValueError("v3 qrels differ from the unchanged frozen labels")
    if snapshot.get("query_only_sha256") != sha256(files["queries.jsonl"]):
        raise ValueError("v3 query-only source snapshot hash mismatch")
    if snapshot.get("evidence_bundles_sha256") != sha256(files["evidence_bundles.jsonl"]):
        raise ValueError("v3 evidence source snapshot hash mismatch")
    if snapshot.get("qrels_sha256") != sha256(files["qrels.tsv"]):
        raise ValueError("v3 qrel source snapshot hash mismatch")
    qrels: dict[str, set[str]] = {}
    pairs: set[tuple[str, str]] = set()
    for row in qrel_rows:
        if set(row) != {"query_id", "corpus_id", "score"}:
            raise ValueError("v3 qrel rows have an unexpected schema")
        if int(row["score"]) <= 0: continue
        pair = (row["query_id"], row["corpus_id"])
        if pair in pairs: raise ValueError("v3 qrels contain duplicate label links")
        pairs.add(pair); qrels.setdefault(pair[0], set()).add(pair[1])
    bundles = {row.get("query_id"): row for row in bundle_rows}
    if (len(pairs) != qrel_count or len(qrel_rows) != qrel_count or set(qrels) != set(query_by_id)
            or len(bundle_rows) != query_count or len(bundles) != query_count):
        raise ValueError("qrel, evidence and query counts differ from the frozen benchmark")
    evidence = {}
    for qid, row in bundles.items():
        if set(row) != {"query_id", "sufficient_evidence_sets"}:
            raise ValueError("v3 evidence bundles must contain only query_id and sufficient_evidence_sets")
        sets = [set(bundle) for bundle in row["sufficient_evidence_sets"]]
        if not sets or any(not bundle for bundle in sets): raise ValueError("v3 evidence bundle is empty")
        if not merged and len({len(bundle) for bundle in sets}) != 1:
            raise ValueError("v3 alternative evidence bundles for one query must have equal chunk counts")
        union = set.union(*sets)
        if union != qrels.get(qid, set()) or not union <= corpus_id_set:
            raise ValueError("v3 evidence bundles, unchanged qrels, and corpus chunk IDs differ")
        evidence[qid] = sets
    if set(bundles) != set(query_by_id): raise ValueError("v3 evidence bundle IDs differ from scored queries")
    result = {
        "root": root, "manifest": manifest, "docs": docs, "queries": queries, "population": [],
        "qrel_rows": qrel_rows, "bundle_rows": bundle_rows, "chunk_manifest": chunks_manifest,
        "query_by_id": query_by_id, "population_by_id": {qid: {"query_id": qid} for qid in query_by_id},
        "corpus_by_id": {row["_id"]: row for row in docs}, "qrels": qrels, "evidence": evidence,
        "evidence_by_query": evidence, "split_queries": {"benchmark": queries},
        "file_hashes": {key: sha256(path) for key, path in files.items()},
        "validation_counts": {"pages": len(corpus_page_ids), "chunks": len(docs), "scored_questions": len(query_by_id),
                              "qrel_pairs": len(pairs), "evidence_bundles": len(bundles),
                              "answerability_rows_transferred": 0},
    }
    if merged:
        if any(type(row["evidence_size"]) is not int
               or row["evidence_size"] != min(map(len, evidence[row["query_id"]])) for row in queries):
            raise ValueError("merged query evidence sizes differ from the evidence bundles")
        sources, sizes = query_strata(queries)
        if set(sources) != {"v5", MULTICHUNK}:
            raise ValueError("merged query source tags differ from the two expected source sets")
        qrel_sources = dict(Counter(query_by_id[row["query_id"]]["source_set"] for row in qrel_rows))
        held = manifest.get("held_exclusion", {})
        if held.get("overlay_sha256") != matrix["snapshot"]["run_exclusion_overlay_sha256"]:
            raise ValueError("merged manifest lacks the frozen hold exclusion attestation")
        result["cpu_reference"] = load_cpu_reference(files[CPU_REFERENCE_FILE], manifest, query_by_id, corpus_id_set, evidence)
        result["validation_counts"].update(source_sets=sources, qrels_by_source_set=qrel_sources,
                                           evidence_size_distribution=sizes, held_ids_excluded=held["count"])
    return result


def load_and_validate(package: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    if package["manifest"].get("package_id") in PROVENANCE_PACKAGES | {"trunglam-rq1-kaggle-private-v3"}:
        return load_and_validate_v3(package, matrix)
    root: Path = package["root"]
    paths = {
        "corpus": "corpus.jsonl",
        "queries": "queries.jsonl",
        "population": "run_population.tsv",
        "qrels": "qrels.tsv",
        "bundles": "evidence_bundles.jsonl",
        "overlay": "run_exclusion_overlay.tsv",
        "chunks_manifest": "chunks_manifest.json",
        "split_manifest": "split_manifest.json",
    }
    is_v1 = package["manifest"].get("package_id") == "trunglam-rq1-kaggle-private-v1"
    if is_v1:
        paths.update({
            "baseline_dev": "run01_dev_predictions.jsonl", "baseline_test": "run01_test_predictions.jsonl",
            "baseline_metrics": "run01_metrics.json", "baseline_selection": "run01_dev_selection.json",
            "baseline_config": "run01_run_config.json", "baseline_manifest": "run01_run_manifest.json",
        })
    for path in paths.values():
        if path not in package["listed_files"]:
            raise ValueError("private dataset is missing an RQ1-required file")
    files = {key: safe_file(root, rel) for key, rel in paths.items()}
    data = {
        "docs": read_jsonl(files["corpus"]),
        "queries": read_jsonl(files["queries"]),
        "population": read_tsv(files["population"]),
        "qrel_rows": read_tsv(files["qrels"]),
        "bundle_rows": read_jsonl(files["bundles"]),
        "overlay": read_tsv(files["overlay"]),
        "chunk_manifest": json.loads(files["chunks_manifest"].read_text(encoding="utf-8")),
        "split_manifest": json.loads(files["split_manifest"].read_text(encoding="utf-8")),
        **({
            "baseline_dev": read_jsonl(files["baseline_dev"]), "baseline_test": read_jsonl(files["baseline_test"]),
            "baseline_metrics": json.loads(files["baseline_metrics"].read_text(encoding="utf-8")),
            "baseline_selection": json.loads(files["baseline_selection"].read_text(encoding="utf-8")),
            "baseline_config": json.loads(files["baseline_config"].read_text(encoding="utf-8")),
            "baseline_manifest": json.loads(files["baseline_manifest"].read_text(encoding="utf-8")),
        } if is_v1 else {}),
        "file_hashes": {key: sha256(path) for key, path in files.items()},
    }
    docs = data["docs"]
    queries = data["queries"]
    population = data["population"]
    corpus_ids = [row.get("_id") for row in docs]
    corpus_id_set = set(corpus_ids)
    page_ids = {row.get("metadata", {}).get("source_page_id") for row in docs}
    if len(corpus_ids) != 619 or len(corpus_id_set) != 619 or len(page_ids) != 119:
        raise ValueError("locked RQ1 corpus dimensions do not match 119 pages / 619 chunks")
    if data["chunk_manifest"].get("documents") != 119 or data["chunk_manifest"].get("chunks") != 619:
        raise ValueError("chunk manifest dimensions mismatch")
    if sha256(files["corpus"]) != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("locked corpus hash mismatch")
    snapshot = package["manifest"].get("source_snapshot", {})
    source_hash_keys = {
        "source_gt_sha256": "source_gt_sha256_not_transferred",
        "source_documents_sha256_not_transferred": "source_documents_sha256_not_transferred",
        "queries_sha256": "query_only_sha256",
        "run_population_sha256": "run_population_sha256",
        "qrels_sha256": "qrels_sha256",
        "evidence_bundles_sha256": "evidence_bundles_sha256",
        "run_exclusion_overlay_sha256": "run_exclusion_overlay_sha256",
    }
    for expected_key, manifest_key in source_hash_keys.items():
        if snapshot.get(manifest_key) != matrix["snapshot"][expected_key]:
            raise ValueError("dataset source snapshot hash differs from the locked RQ1 manifest")
    if data["chunk_manifest"].get("corpus_sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("chunk manifest references a different corpus hash")
    if sha256(files["chunks_manifest"]) != matrix["snapshot"]["chunks_manifest_sha256"]:
        raise ValueError("chunk-manifest SHA-256 mismatch")
    if sha256(files["split_manifest"]) != matrix["snapshot"]["split_manifest_sha256"]:
        raise ValueError("split-manifest SHA-256 mismatch")
    if sha256(files["queries"]) != matrix["snapshot"]["queries_sha256"]:
        raise ValueError("query-only SHA-256 mismatch")
    if sha256(files["population"]) != matrix["snapshot"]["run_population_sha256"]:
        raise ValueError("run-population SHA-256 mismatch")
    if sha256(files["qrels"]) != matrix["snapshot"]["qrels_sha256"]:
        raise ValueError("qrels SHA-256 mismatch")
    if sha256(files["bundles"]) != matrix["snapshot"]["evidence_bundles_sha256"]:
        raise ValueError("evidence-bundle SHA-256 mismatch")
    if sha256(files["overlay"]) != matrix["snapshot"]["run_exclusion_overlay_sha256"]:
        raise ValueError("run-exclusion overlay SHA-256 mismatch")
    chunking = {
        (row["metadata"].get("chunk_strategy"), row["metadata"].get("chunk_size_chars"), row["metadata"].get("chunk_overlap_chars"))
        for row in docs
    }
    if chunking != {("sentence", 600, 0)}:
        raise ValueError("chunker differs from the locked RQ1 snapshot")

    population_by_id = {row["query_id"]: row for row in population}
    query_by_id = {row["query_id"]: row for row in queries}
    if len(population_by_id) != 346 or len(query_by_id) != 346 or set(population_by_id) != set(query_by_id):
        raise ValueError("query-only package population must be exactly the 346 scored IDs")
    if any(set(row) != {"query_id", "text", "group_id", "split"} for row in queries):
        raise ValueError("query-only rows must not contain answer/reference fields")
    if any(not isinstance(row["text"], str) or not row["text"] for row in queries):
        raise ValueError("query-only rows contain empty text")
    for qid, row in query_by_id.items():
        pop = population_by_id[qid]
        if (row["split"], row["group_id"]) != (pop["split"], pop["group_id"]):
            raise ValueError("query/group/split labels differ from run population")
    counts = dict(Counter(row["split"] for row in population))
    if counts != {"dev": 274, "test": 72}:
        raise ValueError("split population must remain 274 dev / 72 test")
    excluded = {row["query_id"] for row in data["overlay"] if row.get("exclude_from_run", "").lower() == "true"}
    if len(excluded) != 4 or excluded & set(population_by_id):
        raise ValueError("run-only exclusion overlay must hold four separate IDs outside the scored population")

    qrels: dict[str, set[str]] = {}
    qrel_pairs: set[tuple[str, str]] = set()
    for row in data["qrel_rows"]:
        if int(row["score"]) <= 0:
            continue
        pair = (row["query_id"], row["corpus_id"])
        if pair in qrel_pairs:
            raise ValueError("duplicate qrel pair")
        qrel_pairs.add(pair)
        qrels.setdefault(pair[0], set()).add(pair[1])
    bundles = {row["query_id"]: row for row in data["bundle_rows"]}
    if len(qrel_pairs) != 432 or set(qrels) != set(population_by_id) or set(bundles) != set(population_by_id):
        raise ValueError("qrels/evidence IDs do not match the locked run population")
    evidence: dict[str, list[set[str]]] = {}
    for qid, row in bundles.items():
        if row["split"] != population_by_id[qid]["split"] or row["group_id"] != population_by_id[qid]["group_id"]:
            raise ValueError("evidence bundle split/group differs from run population")
        sets = [set(bundle) for bundle in row["sufficient_evidence_sets"]]
        if not sets or any(not bundle for bundle in sets):
            raise ValueError("empty evidence bundle")
        union = set.union(*sets)
        if union != qrels[qid] or not union <= corpus_id_set:
            raise ValueError("qrels/evidence bundle/corpus chunk IDs do not agree")
        evidence[qid] = sets

    multi_by_split = {
        split: sum(any(len(bundle) > 1 for bundle in evidence[qid]) for qid, row in population_by_id.items() if row["split"] == split)
        for split in ("dev", "test")
    }
    if multi_by_split != {"dev": 32, "test": 7}:
        raise ValueError("multi-chunk counts differ from locked run01")
    if is_v1:
        if data["baseline_manifest"].get("run_id") != matrix["source_run_id"] or data["baseline_manifest"].get("status") != "completed":
            raise ValueError("frozen run01 reference manifest is missing or mismatched")
        if data["baseline_selection"].get("selected_on_dev") != "tfidf":
            raise ValueError("run01 TF-IDF dev selection was not preserved")
        if data["baseline_manifest"].get("input_sha256", {}).get("corpus.jsonl") != matrix["snapshot"]["corpus_sha256"]:
            raise ValueError("run01 baseline references a different corpus")
        if data["baseline_manifest"].get("input_sha256", {}).get("trunglam-gt-neutral-style.json") != matrix["snapshot"]["source_gt_sha256"]:
            raise ValueError("run01 baseline references a different source GT snapshot")
        source_input_hashes = data["baseline_manifest"].get("input_sha256", {})
        if source_input_hashes.get("documents.jsonl") != matrix["snapshot"]["source_documents_sha256_not_transferred"]:
            raise ValueError("run01 baseline source document index hash differs")
        for key, expected in (
            ("qrels.tsv", matrix["snapshot"]["qrels_sha256"]),
            ("evidence_bundles.jsonl", matrix["snapshot"]["evidence_bundles_sha256"]),
            ("run_population.tsv", matrix["snapshot"]["run_population_sha256"]),
            ("run_exclusion_overlay.tsv", matrix["snapshot"]["run_exclusion_overlay_sha256"]),
            ("chunks-600-manifest.json", matrix["snapshot"]["chunks_manifest_sha256"]),
            ("split-manifest.json", matrix["snapshot"]["split_manifest_sha256"]),
        ):
            if source_input_hashes.get(key) != expected:
                raise ValueError("run01 baseline reference input hashes do not match the locked snapshot")
        if sha256(files["baseline_manifest"]) != snapshot.get("source_run_manifest_sha256"):
            raise ValueError("run01 reference manifest SHA-256 mismatch")
        if len(data["baseline_test"]) != 72 * 4 or len(data["baseline_dev"]) != 274 * 4:
            raise ValueError("run01 reference prediction rows are incomplete")
        for prediction in data["baseline_dev"] + data["baseline_test"]:
            qid = prediction["query_id"]
            if qid not in query_by_id or query_by_id[qid]["text"] != prediction["query_text"]:
                raise ValueError("query-only text differs from the frozen run01 baseline query")
            if prediction["split"] != query_by_id[qid]["split"]:
                raise ValueError("run01 baseline query split differs from query-only assignment")

    if data["split_manifest"].get("source_gt", {}).get("sha256") != matrix["snapshot"]["source_gt_sha256"]:
        raise ValueError("split manifest references a different GT snapshot")
    if data["split_manifest"].get("source_corpus", {}).get("sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("split manifest references a different corpus snapshot")

    if not is_v1 and (len(population_by_id) != 346 or len(set(population_by_id)) != 346 or excluded & set(population_by_id)):
        raise ValueError("v2 benchmark must contain exactly the 346 scored IDs and exclude all overlay holds")
    data.update({
        "query_by_id": query_by_id,
        "population_by_id": population_by_id,
        "corpus_by_id": {row["_id"]: row for row in docs},
        "qrels": qrels,
        "evidence": evidence,
        "evidence_by_query": evidence,
        "split_queries": ({
            "dev": [query_by_id[row["query_id"]] for row in population if row["split"] == "dev"],
            "test": [query_by_id[row["query_id"]] for row in population if row["split"] == "test"],
        } if is_v1 else {
            "benchmark": [{"query_id": row["query_id"], "text": query_by_id[row["query_id"]]["text"],
                           "group_id": row["group_id"]} for row in population]
        }),
        "multi_by_split": multi_by_split,
        "validation_counts": {"pages": 119, "chunks": 619, "scored_questions": len(population_by_id), "dev": 274, "test": 72,
                              "qrel_pairs": 432, "evidence_bundles": 346,
                              "single_dev": 242, "multi_dev": 32, "single_test": 65, "multi_test": 7,
                              "answerability_rows_transferred": 0},
    })
    return data


def load_cpu_reference(path, manifest, query_by_id, corpus_ids, evidence):
    provenance = manifest["cpu_reference"]
    if provenance["source_predictions_sha256"] != CPU_PREDICTIONS_SHA256 or not provenance["run_id"]:
        raise ValueError("merged package requires the pinned out7 CPU predictions")
    expected = {(qid, method) for qid, row in query_by_id.items() if row["source_set"] == "v5" for method in METHODS}
    reference = {}
    for row in read_jsonl(path):
        key = (row["query_id"], row["method"])
        top = set(row["top5_chunk_ids"])
        if (key not in expected or key in reference or len(row["top5_chunk_ids"]) != TOP_K or len(top) != TOP_K
                or not top <= corpus_ids
                or row["full_evidence@5"] != any(bundle <= top for bundle in evidence[key[0]])):
            raise ValueError("CPU reference contains an invalid query, method, ranking or evidence flag")
        reference[key] = row
    if reference.keys() != expected:
        raise ValueError("CPU reference must cover all v5 query-method pairs exactly once")
    return reference

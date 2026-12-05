# Trung Lâm evaluation

This is the single public entry point for the three research questions. The public tree contains runner code, protocol/status documentation, schemas, and synthetic fixtures only. Real corpus files, questions, references, qrels, Kaggle inputs, notebook outputs, and checkpoints stay in the ignored local package under `shared/private-package/`.

| RQ | Open | Current state |
|---|---|---|
| RQ1 — retrieval | [RQ1 runner and Kaggle report entrypoint](rq1/README.md) | The latest Kaggle attempt reached preflight, then failed at dependency import before dev selection; no retrieval metrics or predictions were produced. Test72 remains a seen-test diagnostic. |
| RQ2 — answer generation | [RQ2 status](rq2/README.md) | The reviewed-set comparison is not run. Historical gold-context pilots used draft labels and remain exploratory. |
| RQ3 — end-to-end RAG | [RQ3 status](rq3/README.md) | The requested frozen TF-IDF top-5 comparison is not run. Historical BM25 top-5 pilots are archived separately. |
| Shared | [Shared schemas and package guide](shared/README.md) | Public schemas, validator, fabricated examples, agent guide and guarded dataset-version updater; common private RQ2/RQ3 pilot inputs are stored once. |

## Quickstart

From the repository root:

```bash
python3.11 artifacts/trunglam/rq1/run.py --mode smoke
```

The output uses synthetic data and is ignored by Git. Do not treat smoke metrics as benchmark scores. Full-mode RQ1 instructions are in [rq1/README.md](rq1/README.md).

## Private package

In the maintained local worktree, the private package root is `artifacts/trunglam/shared/private-package/` (Git ignored). It has `rq1/`, `rq2/`, `rq3/`, `shared/`, and `archive/` sections. The package manifest records file hashes. Do not stage or push that directory. Other historical source directories remain in the original internal checkout because they are untracked and referenced by existing manifests/scripts; the private migration map records their copy, duplicate, or retention status.

# Shared RQ resources

- [`dataset-package/`](dataset-package/README.md): public redacted data card, schemas, validator, and synthetic examples.
- `private-package/shared/kaggle/rq23-joint-pilot/`: local-only shared inputs and historical RQ2/RQ3 Kaggle artifacts. Kept once because the same pilot bundle feeds both conditions.
- RQ1's smoke fixture stays in [`../rq1/run.py`](../rq1/run.py) so it does not duplicate corpus rows in another fixture file.

The private package is ignored by Git. Before sharing it, validate its manifest and confirm the recipient is authorized for the corpus and Kaggle artifacts.

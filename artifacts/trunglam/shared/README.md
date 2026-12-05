# Shared RQ resources

- [`AGENT_GUIDE.md`](AGENT_GUIDE.md): shared operating rules and safe dataset-version procedure.
- [`version_dataset.py`](version_dataset.py): checks the private local lock, pinned package hashes, remote visibility/version, and next-version package; it only calls `kaggle datasets version`, never dataset creation. Its default is dry-run.
- [`dataset-package/`](dataset-package/README.md): public redacted data card, schemas, validator, and synthetic examples.
- `private-package/shared/kaggle/rq23-joint-pilot/`: local-only shared inputs and historical RQ2/RQ3 Kaggle artifacts. Kept once because the same pilot bundle feeds both conditions.
- RQ1's smoke fixture stays in [`../rq1/run.py`](../rq1/run.py) so it does not duplicate corpus rows in another fixture file.

The private package is ignored by Git. Before sharing it, validate its manifest and confirm the recipient is authorized for the corpus and Kaggle artifacts.

Run the updater's isolated mock checks from the repository root:

```bash
python3 artifacts/trunglam/shared/version_dataset.py --self-test
```

Real verification requires the ignored local `artifacts/trunglam/dataset.lock.json`, a local byte-for-byte copy of the pinned release, and the Kaggle CLI authenticated through `KAGGLE_API_TOKEN`. `--verify-only` performs read-only remote checks. A candidate version defaults to dry-run; `--publish` is the only mutating mode. The current local-only handoff is `artifacts/trunglam/shared/private-package/HANDOFF.md`; it is not tracked or pushed.

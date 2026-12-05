# Trung Lâm agent guide

- Keep the three research questions separate. RQ1 uses the locked run01 corpus, chunker, query split and qrels. RQ2 uses reviewed gold context; RQ3 uses the frozen retriever context.
- Treat the 72 test questions as previously viewed diagnostics, never as a new holdout. Do not use them for selection, tuning, augmentation or SFT.
- Keep real corpus, questions, references, qrels, predictions, Kaggle metadata and notebook outputs under the ignored local private package. Public Git may contain code, redacted documentation, schemas and synthetic fixtures only.
- Before a Kaggle dataset-version change, inspect the candidate package and run `version_dataset.py --self-test`. Then use `--verify-only` to check the private local lock, its pinned manifest bytes, remote owner/slug, remote version and privacy. A mismatch blocks the update.
- For a candidate package, verify its manifest, per-file hashes, Kaggle metadata ref, release version and exact flat file inventory. Run the updater without `--publish` first. The only write operation is `kaggle datasets version`; the program has no create fallback and never changes the local lock.
- Keep Kaggle credentials in the local process environment. Never print, commit or put them in a notebook, command log or dataset.
- Preserve historical packages and run outputs. A new dataset version does not change a prior run's pin; update a private lock only after verifying the remote version and manifest hash.

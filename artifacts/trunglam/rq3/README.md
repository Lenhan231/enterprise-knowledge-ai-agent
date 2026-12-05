# RQ3 — generation with frozen TF-IDF top-5 context

## Current status

**No RQ3 generation run has used the requested frozen TF-IDF top-5 rankings.** The frozen run01 retrieval output does contain ordered TF-IDF top-5 rows for its locked dev/test queries; those private inputs are preserved under the RQ1 package. This public repository contains no real predictions or scores.

## Historical private pilot

The saved joint RQ2/RQ3 Kaggle pilot supplied BM25 top-5 contexts, not TF-IDF top-5. It used draft questions/qrels and is archived as historical exploratory work only. Its notebooks, input bundle, kernel metadata, commands, configs, outputs, and logs live once in `shared/kaggle/rq23-joint-pilot/` inside the ignored private package; they are not relabeled as the current RQ3 experiment.

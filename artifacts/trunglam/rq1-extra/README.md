# RQ1 add-on (outside the frozen result)

Two small analyses on top of the frozen RQ1 result. They change nothing in `../rq1/`.

- `sensitivity.py` + `sensitivity_exclusions.json`: does the method ranking survive removing doubtful questions (22 rejected once by an automated reviewer, 13 flagged by at least one of three human raters, 16 whose answer chunk has an unlabelled identical twin) or counting identical twins as correct? Reads the frozen `predictions.jsonl`.
- `run_embeddings.py`: would a larger embedding model (BAAI/bge-m3, multilingual-e5-base) change the conclusion? Reuses the frozen code and only swaps the encoder. Exploratory: the frozen seven methods keep MiniLM.

Results and discussion: [`../rq1/README.md`](../rq1/README.md#phân-tích-bổ-sung-ngoài-phần-đóng-băng).

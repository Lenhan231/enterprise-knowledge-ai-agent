# Colab drivers (RQ2 post-hoc runs)

Each folder holds the `driver.py` that was uploaded to a Colab VM, together with `code.zip` (this repo) and, where needed, `runs.tgz` (saved test runs). The driver was then run on the VM. Outputs are in `../results/`.

Names used below: G is the experiment with the small encoder e5-small read with MaxP. G (a) is the original model, G (b) is fine-tuned on labels only, G (c) is fine-tuned and distilled from AITeamVN, and `b_m` is a control with the settings of (c) but no distillation. See the word list at the top of [`../README.md`](../README.md).

| Folder | Date | What it runs | Output |
|---|---|---|---|
| `test-g/` | 14/12 | G (b) and (c) on test (the locked test run) | `results/test-g/` |
| `posthoc-g/` | 16/12 | e5-small base on test | `results/posthoc-g/a_base/` |
| `latency/` | 16/12 | per-question timing of all models on one machine (L4 + Xeon) | `results/latency-all/` |
| `ctrl-g/` | 17/12 | matched-config distillation control b_m | `results/ctrl-g/` |
| `h1/` | 18/12 | G (c) re-encoded with all top-100 scores, then G + BM25 hybrid (RRF, weighted; the BM25 weight w chosen on dev) on dev and test. Replaces the first scoring of 16/12, which had only 5 dense scores per question | `results/posthoc-g/hybrid/` |

`ctrl-g/` has three extra files. `launch.py` starts the driver with nohup so it survives a lost `colab exec` connection. `status.py` and `peek.py` are used to poll it, and `getlog.py` fetches the log tail.

`results/robust-test/` comes from `robust_test.py` (cluster bootstrap and the without-Decree-100 analysis), which runs locally on the downloaded runs.

Reproducibility notes:
- Models loaded by the repo code (`common.py`, `small_g.py`) are pinned to a revision. The HF downloads in `latency/driver.py` (`snapshot_download` of the three fine-tuned checkpoint repos) are not pinned and take the default branch at run time.
- `runs.tgz` (used by `posthoc-g/` and `ctrl-g/`) and `e5_b.tgz` (used by `latency/`) are inputs that are not in this repo. They were built from the saved test runs and the e5-small (b) checkpoint kept outside the repo, so these drivers cannot be rerun from the repo alone. The small result reports are in `../results/` (`test-merged/`, `test-g/`, `ctrl-g/`, `posthoc-g/`, `latency-all/`, `robust-test/`).

# Colab drivers (RQ2 post-hoc runs)

Each folder holds the `driver.py` that was uploaded to a Colab VM, together with `code.zip` (this repo) and, where needed, `runs.tgz` (saved test runs). The driver was then run on the VM. Outputs are in `../results/`.

| Folder | Date | What it runs | Output |
|---|---|---|---|
| `test-g/` | 14/12 | G on test (the locked test run) | see README, section G |
| `posthoc-g/` | 16/12 | e5-small base and G + BM25 hybrid on test | `results/posthoc-g/` |
| `latency/` | 16/12 | per-question timing of all models on one machine (L4 + Xeon) | `results/latency-all/` |
| `ctrl-g/` | 17/12 | matched-config distillation control b_m | `results/ctrl-g/` |

`ctrl-g/` has three extra files. `launch.py` starts the driver with nohup so it survives a lost `colab exec` connection. `status.py` and `peek.py` are used to poll it, and `getlog.py` fetches the log tail.

`results/robust-test/` comes from `robust_test.py` (cluster bootstrap and the without-Decree-100 analysis), which runs locally on the downloaded runs.

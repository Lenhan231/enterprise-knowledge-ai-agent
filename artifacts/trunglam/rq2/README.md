# RQ2 — answer generation with gold context

## Current status

**Not run on the current reviewed evaluation set.** The intended comparison gives each base and SFT version of the same LLM the same question, gold context, prompt, answer schema, and decoding settings. Training data and final reviewed evaluation labels are not part of this public repository.

## Historical private pilot

The only located Kaggle work is exploratory and uses draft questions/qrels: a pre-SFT pilot over 16 questions, plus Qwen and Gemma SFT pilots with 9 draft training rows and 15 draft holdout questions. Gold-context predictions and metrics exist in the private package. They do not establish a thesis result and are not scores for the current reviewed set.

The archived Kaggle input, model notebooks, metadata, commands, configs, outputs, and logs are stored once in `shared/kaggle/rq23-joint-pilot/` inside the ignored private package. RQ2 uses the `rq2_gold_context` condition there. No new Kaggle run or upload was started for this reorganization.

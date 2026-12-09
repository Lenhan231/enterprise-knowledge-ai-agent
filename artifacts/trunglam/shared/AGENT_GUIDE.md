# Trung Lâm agent guide

- Keep the three research questions separate. RQ1 compares retrieval, RQ2 uses reviewed gold context, RQ3 uses the frozen RQ1 retriever context.
- The 72 test questions are a previously viewed diagnostic set, never a new holdout. Do not use them for selection, tuning, augmentation or SFT.
- Data lives on Kaggle, code and documents live on GitHub. Do not commit corpus, questions, labels, predictions or credentials. Local data stays under the ignored `shared/private-package/`.
- A new dataset version does not change the pin of an earlier run.

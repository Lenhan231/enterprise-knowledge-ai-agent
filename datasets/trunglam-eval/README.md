# Trung Lâm evaluation package

The primary executable is [`artifacts/trunglam-rq1/`](../../artifacts/trunglam-rq1/README.md); this directory provides supplementary redacted data documentation and schemas.

This directory contains public documentation and validation tooling only. The actual corpus, question set, references, retrieval judgments, predictions, and private manifests are not stored in this repository.

## Public contents

- `DATA_CARD.md`: redacted description of the internal snapshot and its limitations.
- `schema/`: JSON Schemas for a package manifest and multi-evidence draft row.
- `examples/`: explicitly synthetic data for schema illustration and validator smoke checking.
- `tools/validate_package.py`: standard-library-only manifest, checksum, and draft-row validator.
- `frozen/run01/` and `supplemental/draft/`: instructions for populating these directories in a private package. They intentionally contain no internal data in this public repository.

## Private package layout

Keep private files outside the public Git checkout. A private package may use:

```text
private-package/
  README.md
  DATA_CARD.md
  manifest.json
  SHA256SUMS.txt
  frozen/run01/       # immutable run inputs, config, outputs, and hashes
  supplemental/draft/ # unscored candidate questions and review notes
```

The validator checks the manifest file list and SHA-256 values. It also checks multi-evidence candidate rows when the manifest marks a file as `multievidence_draft_jsonl`. Keep OR alternatives as separate arrays and AND-required chunk IDs inside each array; do not flatten them into ordinary qrels.

## Use

```bash
python datasets/trunglam-eval/tools/validate_package.py \
  datasets/trunglam-eval/examples/package-manifest.synthetic.json \
  datasets/trunglam-eval
```

The example package contains fabricated identifiers and facts only. It is not a sample from the Trung Lâm corpus and is not a benchmark item.

## Data access

No permission to redistribute the source text is implied by this documentation. Obtain the private package and any required source-use approval through an authorized channel. Do not place private dataset files, credentials, or run outputs in this repository.

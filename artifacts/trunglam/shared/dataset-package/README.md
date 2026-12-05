# Trung Lâm evaluation package

The single public entry point is the [Trung Lâm RQ root](../../README.md), with the runnable [RQ1 artifact](../../rq1/README.md). This directory provides shared redacted data documentation and schemas.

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
  manifest.json
  SHA256SUMS.txt
  rq1/
    manifest.json
    frozen/run01/       # immutable run inputs, config, outputs, and hashes
    supplemental/draft/ # unscored candidate questions and review notes
  rq2/
  rq3/
  shared/               # one copy of inputs/notebooks shared by RQ2/RQ3
  archive/
```

Pass `private-package/rq1/manifest.json` and `private-package/rq1/` to the validator for the frozen RQ1 snapshot. The validator checks the manifest file list and SHA-256 values. It also checks multi-evidence candidate rows when the manifest marks a file as `multievidence_draft_jsonl`. Keep OR alternatives as separate arrays and AND-required chunk IDs inside each array; do not flatten them into ordinary qrels.

## Use

```bash
python artifacts/trunglam/shared/dataset-package/tools/validate_package.py \
  artifacts/trunglam/shared/dataset-package/examples/package-manifest.synthetic.json \
  artifacts/trunglam/shared/dataset-package
```

The example package contains fabricated identifiers and facts only. It is not a sample from the Trung Lâm corpus and is not a benchmark item.

## Data access

No permission to redistribute the source text is implied by this documentation. Obtain the private package and any required source-use approval through an authorized channel. Do not place private dataset files, credentials, or run outputs in this repository.

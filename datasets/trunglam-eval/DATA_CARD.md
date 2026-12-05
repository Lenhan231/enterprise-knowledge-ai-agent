# Data card: Trung Lâm retrieval evaluation snapshot

## Public summary

This card describes a private, text-only snapshot prepared for an internal retrieval evaluation. This public repository does not contain that snapshot, its source pages, query rows, answer references, relevance judgments, rankings, or predictions.

| Property | Redacted public description |
| --- | --- |
| Source | Vietnamese corporate website content; page-level URLs are withheld here |
| Snapshot size | 119 retained HTML-derived pages and 619 sentence chunks |
| Content groups | Company, contact, processes, projects, recruitment, services |
| Extraction | Saved HTML text extraction with page-specific content selection and boilerplate removal |
| Chunking | Sentence-aware; up to 600 characters; zero overlap |
| Collection date | Not verified in the preserved crawl metadata |
| Source rights | Not established by this card; public availability does not by itself grant redistribution rights |
| Data release | No source text, questions, references, qrels, or model outputs are released here |

## Intended use

The private snapshot supports controlled retrieval-method evaluation over the same fixed corpus. It is not a general-purpose Vietnamese knowledge dataset, and this repository is not a benchmark release. Evaluation split labels were described as provisional in the run record. A supplemental multi-evidence shortlist contains five review-only candidates; their source pages overlap existing dev/test neighborhoods, so they are not an independent holdout.

## Collection and processing limits

The source audit used HTML pages and same-site links. Linked PDFs, media, and forms were not ingested or OCR-processed. The crawl was stopped after narrowing to the enterprise-content scope; it is not a complete archive of the website. Exact URL inventories, page-level decisions, query counts, split sizes, evaluation metrics, and content checksums remain in the private package.

The retained corpus includes some repeated or near-repeated text. Deduplication and scope decisions were based on normalized page text, URL/source metadata, and review notes; generic repeated content is not necessarily evidence of a shared fact. A 600-character sentence chunking view is the run corpus. A separate diagnostic chunk size exists and must not be mixed with the run corpus or its qrels.

## Known limitations

- The run is an internal pilot and does not establish generalization to unseen source pages.
- HTML extraction may omit information rendered only in images or linked files.
- Text normalization and chunk boundaries can split a fact across adjacent chunks.
- A source-page connection is not, by itself, proof that two questions share a fact; semantic leakage review remains necessary.
- No redistribution license or source-owner approval is asserted here.

For the private manifest, exact source examples, filtering counts, and frozen run records, see the separately controlled internal package. Do not add that package to this public branch.

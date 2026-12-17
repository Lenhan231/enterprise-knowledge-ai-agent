# Enterprise Knowledge AI Agent

A capstone prototype for Vietnamese enterprise document Q&A, business analytics and evidence-grounded decision support. It combines document processing, retrieval-augmented generation (RAG), read-only SQL and role-based access control.

**FPT University · Capstone FA26AI48 · Fall 2026**

## Features

- **Document AI:** layout detection, Vietnamese OCR, table extraction and structured document ingestion.
- **Invoice extraction:** LLM-based extraction of headers and line items into reviewable JSON; approved records are stored separately from the knowledge index.
- **Knowledge Agent:** multilingual hybrid retrieval, reranking, source citations and claim verification.
- **SQL Agent:** read-only analytics with metric definitions, query validation and permission checks.
- **Auto mode:** bounded orchestration of Knowledge and SQL agents for mixed questions.
- **Dashboard & Report:** SQL-backed KPIs, charts and evidence-grounded business reports.

## Architecture

```mermaid
flowchart TD
    U[Web application] --> API[FastAPI / Auth / RBAC]
    API --> P[Document processing]
    P --> C[Chunking and embeddings]
    C --> K[(Knowledge index)]
    P --> I[Invoice extraction and human review]
    I --> D[(Commerce database)]
    API --> R[Agent router]
    R --> A[Knowledge Agent]
    R --> S[SQL Agent]
    K --> A
    D --> S
    A --> O[Cited answers / Reports]
    S --> O
    S --> H[Dashboards]
```

**Stack:** Python, FastAPI, Docling, PP-DocLayoutV3, RapidOCR, VietOCR, TableFormer, multilingual E5, MiniLM, PostgreSQL/pgvector, Supabase, Docker Compose and external LLM APIs.

## Thesis study: Vietnamese legal retrieval (Zalo Legal)

After the 2 Dec 2026 review, the thesis evaluation moved to a public benchmark. The current experiments live on branch `dataset/trunglam-eval` in [artifacts/zalo-legal/](artifacts/zalo-legal/):

- **RQ1** public retrieval methods, **RQ2** fine-tuned (distilled) embedding, **RQ3** fine-tuned (distilled) reranker, **RQ4** the pipeline on data from other sources and domains.
- Data: GreenNode/zalo-ai-legal-text-retrieval-vn, 61,425 law articles, 788 test questions; 7 off-Zalo sets for RQ4 (ALQAC 2023/2024/2025, ALQAC ViRE subset, CSConDa, EduCoQA, ViHealthQA).
- Results are frozen as of commit `87c86af` (17 Dec 2026); see the freeze note at the top of [artifacts/zalo-legal/README.md](artifacts/zalo-legal/README.md).

The table below is the earlier capstone benchmark (53-question retrieval test, synthetic policy corpus). It has a different scope and is kept for history.

## Evaluation

Selected results from the final capstone evaluation:

| Component | Result | Evaluation scope |
| --- | --- | --- |
| Layout detection | 67.1% macro F1 | 51 development pages, IoU ≥ 0.50 |
| VietOCR | CER 5.59% → 1.56%; WER 10.12% → 4.36% | 1,299 held-out printed lines |
| Invoice extraction | 50% invoice exact; 91.1% item-row exact | 50 synthetic invoices, fixed OCR, Gemini 3.1 Flash-Lite |
| Retrieval | nDCG@10: 0.77 MiniLM / 0.84 BGE | 53 answerable test questions |
| Knowledge Agent | 52/60 correct (87%); 55/60 with BGE | Locked test set |
| SQL Agent | 10/30 answerable questions correct | 40-case benchmark |
| Dashboard / Report | 17/20 / 38/40 passed | Fixed-input replay |

Results are component-level benchmarks, not guarantees for the current deployment. Business data and the evaluated policy corpus are synthetic. Full-page parser validation, broader access-control tests and end-to-end Auto evaluation remain open.

Evaluation scripts and retained results: [evaluation/](evaluation/) · [artifacts/](artifacts/).

## Quick start

Requirements: Docker Compose v2, a development Supabase project and configured LLM provider credentials.

```bash
git clone https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git
cd enterprise-knowledge-ai-agent
cp .env.example .env
```

Configure `.env` using the [deployment guide](docs/deployment-guide.md), including the database connection, server-only credentials, demo accounts, auth secret and internal service token. Apply the Supabase migrations to your development database before starting the services.

```bash
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 1800
curl -fsS http://127.0.0.1:8000/health
```

The Compose stack runs the backend on port 8000; Supabase and the hosted frontend are external. For local Python development, database migration commands and troubleshooting, see the [deployment guide](docs/deployment-guide.md). Never commit `.env`.

## Repository

| Path | Purpose |
| --- | --- |
| [src/app/](src/app/) | API, authentication and web interface |
| [src/document_processing/](src/document_processing/) | Parsing, OCR and invoice extraction |
| [src/core/](src/core/) | Chunking, retrieval, agents and database access |
| [supabase/](supabase/) | Database migrations |
| [evaluation/](evaluation/) · [artifacts/](artifacts/) | Benchmark scripts and evidence |
| [tools/](tools/) · [tests/](tests/) | CLI workflows and automated tests |
| [docs/](docs/) | Technical and deployment documentation |

## Documentation

[Deployment guide](docs/deployment-guide.md) · [User guide](docs/user-guide.md) · [Document processing](src/document_processing/docs/document-processing.md) · [Invoice pipeline](src/document_processing/docs/invoice-pipeline.md) · [Retrieval & RBAC](docs/technical/retrieval-rbac.md) · [Agent orchestration](docs/technical/agent-orchestration-implementation.md)

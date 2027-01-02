# Enterprise Knowledge AI Agent

Ask questions about company documents in Vietnamese and get answers that cite their sources. The system reads PDFs, scans and Office files, searches only the documents your role may read, and shows the passage behind each answer. It also answers questions about business data, builds dashboards and reports, and extracts invoices for review.

**FPT University · Capstone FA26AI48 · Fall 2026**

![A Vietnamese question answered from a PDF, with the cited page in the Sources panel](docs/images/cited-answer.png)

## What it does

- **Answers with sources.** Every citation names the document, page and passage it came from.
- **Respects roles.** Documents a role may not read are filtered out before the search, so they never reach the language model.
- **Reads real files.** PDF, Word, Excel, PowerPoint, text and images, with layout detection, table extraction and Vietnamese OCR for scans.
- **Lets administrators tune the search.** The Configuration page shows the whole pipeline: OCR, chunking, embedding model, reranker, question rewriting, answer model and instruction. A test question shows what each step did.
- **Records what happened.** Agent Monitoring keeps each search, its token use and the ratings users gave.
- **Works with business data.** A read-only SQL agent, saved dashboards and reports with evidence.
- **Extracts invoices.** Headers and line items become a draft that a person must review.

## How it works

```mermaid
flowchart LR
    U[Web workspace] --> API[Backend API<br/>sign-in, roles, agents]
    API --> P[Document processing<br/>layout, tables, OCR]
    P --> E[Embedding service]
    E --> DB[(PostgreSQL + pgvector<br/>on Supabase)]
    API --> R[Retrieval service<br/>filters by role]
    DB --> R
    R -->|30 passages| K[Reranker service]
    K -->|best 5| API
    API --> L[Language model<br/>through Groq]
    L --> U
```

1. An uploaded file is parsed and cut into passages of at most 512 tokens that overlap by 256.
2. The embedding model turns each passage into a vector and stores it.
3. For a question, the system finds the 30 closest passages the user may read, and the reranker keeps the best 5.
4. The language model answers from those passages and cites them.

**Built with** Python 3.11, FastAPI, Docling, PP-DocLayoutV3, VietOCR, Sentence Transformers, PostgreSQL with pgvector, Supabase and Docker Compose. The web page is hosted on Vercel.

## Research: can small models do the search?

Our server has no GPU, so we trained two small models from the larger AITeamVN models (distillation) and compared the pairs. The score is nDCG@10, from 0 to 1, higher is better.

| Embedding + reranker | Zalo Legal, 788 questions | 100 office documents, 85 questions | Time per question on our server | Encoding all 100 documents | Model size |
| --- | ---: | ---: | ---: | ---: | ---: |
| AITeamVN + AITeamVN | **0.887** | **0.736** | 132 s | 163 min | 4.5 GB |
| **Our two small models**, fine-tuned from E5-small and mMiniLM | 0.854 | 0.621 | **11 s** | **24 min** | **0.9 GB** |
| Public E5-base + mMiniLM, not fine-tuned | 0.745 | 0.599 | 13.3 s | 62 min | 1.6 GB |

- We fine-tuned the embedding from [E5-small](https://huggingface.co/intfloat/multilingual-e5-small) and the reranker from [mMiniLM](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1), 118M parameters each. Fine-tuning does not change a model's size: the last row is larger because it uses E5-base (278M). On Zalo Legal, each tested on its own, the embedding rose from 0.701 to 0.788 and the reranker from 0.753 to 0.840.
- On Vietnamese law, our small pair scores about 0.03 lower than the large pair, at a fifth of the size.
- On office documents the gap is wider. Our pair is also too close to the untuned public pair to claim an improvement there.
- Time per question covers search and reranking only, not the answer model. In the web application our pair took 25 to 39 s.

Models: [small embedding](https://huggingface.co/EroEroz/zalo-legal-e5small-distill) · [small reranker](https://huggingface.co/lenhanm1/zalo-legal-mminilm-distill). Code, data and all results: [artifacts/zalo-legal](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/tree/dataset/trunglam-eval/artifacts/zalo-legal) on the `dataset/trunglam-eval` branch (in Vietnamese).

## Results of the other parts

| Part | Result | Tested on |
| --- | --- | --- |
| [Vietnamese OCR](artifacts/vietocr-finetuning/) | Character errors 5.59% → 1.56%, word errors 10.12% → 4.36% after training | 1,299 printed lines |
| [Layout detection](artifacts/layout-detection/) | 67.1% macro F1 | 51 development pages |
| [Invoice extraction](artifacts/invoice-experiment-download-2026-11-12/) | 91.1% of item rows and 50% of whole invoices exactly right, with Gemini 3.1 Flash-Lite | 50 synthetic invoices |
| [Answers from documents](artifacts/evaluation/vietstyle-v3/) | 52 of 60 correct (version of 21 November 2026) | Synthetic company policy |
| [SQL agent](artifacts/sql-agent-bussiness/) | 10 of 30 answerable questions correct | 40-case benchmark |
| [Dashboards and reports](artifacts/evaluation/final_evaluation/) | 17 of 20 and 38 of 40 checks passed | Replay with fixed inputs |

Each part was tested on its own. The answers of the current version have not been graded yet, and the business data is synthetic.

## Quick start

### What you need

- Docker with Compose 2.24 or newer. On Windows and Mac that is Docker Desktop.
- An internet connection for the first start. No account, API key or `.env` file.

| | Needed | Measured |
| --- | --- | --- |
| Memory (RAM) for Docker | **12 GB** | 9 to 10.5 GB in use on clean machines that had exactly 12 GB, after uploads with charts, searches and answers. Long scanned files were not tested at this size |
| The same, to also read invoices without a key | **16 GB** | 3.5 GB more while the invoice model runs |
| Graphics memory (VRAM) | **0 GB** | Everything runs on the processor; a graphics card is not used even if there is one |
| Free disk | **40 GB** | 26 GB of images, 4 GB of models and data, 1.5 GB for the invoice model |
| Processor | 4 cores | Intel, AMD or ARM, such as a Mac with an Apple chip. The times below are from 4 cores; more cores are faster |

With a Groq key the local language model and the chart reader are not loaded, which saves 2.5 to 4.5 GB of memory.

Docker Desktop gives containers only part of the computer's memory, often half, so a 16 GB computer may offer 8 GB. Raise it under Settings → Resources on a Mac, or with `memory=12GB` under `[wsl2]` in `%UserProfile%\.wslconfig` on Windows, then restart Docker.

### Start

```bash
git clone https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git
cd enterprise-knowledge-ai-agent
docker compose up
```

Wait until `web-1` has started, then open <http://localhost:3000>. The first start builds the images and downloads the models: 6 minutes on a GitHub runner, longer on a slower connection. Later starts reuse them.

| User name | Password | Can do |
| --- | --- | --- |
| `admin` | `local-demo` | Everything |
| `analyst` | `local-demo` | Documents for finance, sales data |
| `viewer` | `local-demo` | Documents for employees |

These passwords are public, so the ports open on your own computer only. Do not use this setup as a public server.

### Try it

1. Sign in as `admin` and upload [the inventory policy](data/raw/VietStyle_Inventory_Policy_Pack/01_Inventory_Management_Policy_Manual.docx). The document list starts empty.
2. Ask "Kiểm kê chu kỳ được thực hiện bao lâu một lần?" to get an answer from that document.
3. Ask "Doanh thu tháng 10 năm 2026 là bao nhiêu?" to get an answer from the sales data. That data is made up, covers 2025 and 2026, and is not the data of the online demo.

### Which language model answers

| | Without a Groq key | With a Groq key |
| --- | --- | --- |
| Model | [Qwen3.5-2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF), open weights, on your computer | Qwen3.8-27B at Groq |
| Extra download | 1.3 GB | None |
| Answer from a document | 20 s to 2 minutes on a 4-core machine without a GPU, depending on the processor | Faster, and better on hard questions |
| Your questions and passages | Stay on your computer | Are sent to Groq |
| Question check (guardrails) | Fixed rules, then the same open-weight model, about 1–2 s on a CPU | Fixed rules, then `openai/gpt-oss-safeguard-20b`, about 0.5 s |

The small model is a fallback. It answers most simple questions about the inventory policy, and made nothing up when the policy had no answer, but it can leave out part of an answer or add a wrong detail: asked how often stock is counted, it once named only the weekly group and left out the monthly and quarterly ones. Common sales questions, such as revenue by month, are written by code and do not depend on the model.

To use Groq, create a free key at <https://console.groq.com/keys> and do one of these:

- add it on the Configuration page; the next answer uses Groq, no restart needed; or
- start with `GROQ_API_KEY=gsk_... docker compose up`; the local model is then not downloaded.

To try another open model, name a GGUF repository on Hugging Face: `LOCAL_LLM_MODEL=unsloth/Qwen3.5-4B-GGUF:Q4_K_M docker compose up`. That one is 2.7 GB, and slower.

#### Use it as a backup for Groq

With a key, chat questions fail once every Groq key has reached its daily limit, or while Groq is down. To let the open-weight model answer them instead, add this line to `.env` and run `docker compose up -d`:

```
LOCAL_LLM_URL=http://llm:8080/v1
```

- Groq still answers whenever it can. After a failure it is tried again within 5 minutes.
- An administrator can change this on the page, without a restart: **Configuration → Answer model → Qwen on our server**. The choices are **Off (Groq only)**, **Backup (if Groq fails)**, which is the default, and **On (every chat question)**, which is the way to try the small model while Groq works. **Report settings** and **Use defaults** turn **On** back to **Backup**.
- Answers are slower and weaker meanwhile, see below: 30 seconds to 2 minutes for a document question in our tests with a key that Groq refuses. The waiting limit becomes 8 times longer, for these questions only.
- It covers the chat and its question check. Dashboards, reports, and pictures in the question box still need Groq when a key is set.
- It needs 1.3 GB of disk and up to 3.5 GB of memory: 2.5 to 3.2 GiB measured, steady over ten questions. After 10 minutes without a question it gives most of that back: it then holds about 0.4 GiB, plus 1.2 GiB of file cache that Linux frees when another program needs it. The next question takes about 5 seconds longer. Without this line nothing is downloaded.

### What is weaker without a key

Nothing needs a key. One Groq key improves all of this:

- **Answers from documents:** slower, and the small model sometimes forgets to name its source. It must then pick one of the passages it was given, or the answer is not shown. Open the source to check it. When the documents do not hold the answer, you may see "Chưa thể kiểm chứng đầy đủ câu trả lời" ("the answer could not be fully verified") instead of a plain "not found".
- **Greetings:** "hi", "xin chào", "bạn là ai" or "cảm ơn" get a fixed reply at once. Other small talk may still be searched in the documents, which takes 1.5 to 3 minutes, and the reply rambles.
- **Sales data:** revenue of one month, month by month, or two months compared, and the number of invoices waiting, take about a second. Other questions, such as the best-selling products, need SQL that the small model could not write in our tests (0 of 6 questions, on two machines), so the chat usually says within a few seconds that it cannot answer them and names questions that work. A follow-up such as "Còn tháng 9 thì sao?" still takes up to 4 minutes and fails, so ask the full question.
- **Dashboards and reports:** the ready-made stock dashboard, monthly charts of revenue, cost, gross profit or orders, and the sales and stock reports with their PDF work. Other dashboards described in words failed (0 of 2), and so did a report written from documents.
- **Invoices:** without a Gemini or Groq key, the team's small model reads them on your computer. The first one downloads 1.5 GB; each takes 2 to 6 minutes and 3.5 GB more memory, and some fields come out wrong, so check the draft before you approve it.
- **Charts in documents:** the open-weight [PaddleOCR-VL 1.6](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6), in a [smaller copy](https://huggingface.co/LunarOilRig/PaddleOCR-VL-1.6-GGUF-Q4), reads them on your computer. A page with one chart takes 10 to 25 seconds on Intel and 40 to 60 seconds on ARM. The model needs 1.2 GB of memory and gives most of it back a minute later.
  - On clean Intel and ARM machines, the questions about 6 test files with a chart were all answered correctly. In a second test it read 15 of 16 charts correctly, all drawn by us; the last one had overlapping month names and came out with wrong names. Names can lose an accent, so open the source to check.
  - A chart it cannot read, or one it does not reach within 4 minutes for the whole file, keeps its names only, and the text says that the numbers are missing.
  - The model (0.9 GB) is downloaded after the page opens. Upload charts once `docker compose ps charts` says `healthy`.
  - Charts drawn in Word or PowerPoint need no model and no key: their numbers are in the file.
- **Pictures in documents and in the question box:** without Groq they are read with OCR instead of being described.

### Stop, start over, fix problems

| To | Do |
| --- | --- |
| Stop | `docker compose down`; your files and database are kept |
| Start over, **deleting** the uploaded files and the local database | `docker compose down -v` |
| Get new code, including new tables | `git pull`, `docker compose down -v`, `docker compose up --build` |
| Use another port than 3000 | `WEB_PORT=3001 docker compose up` |
| See why a part does not start | `docker compose ps`, then `docker compose logs <name>` |

If a container stops with exit code 137, give Docker more memory. The page opens only after the language model has been downloaded; follow it with `docker compose logs -f llm`.

GitHub repeats this on a clean machine whenever the setup changes: start, sign in, upload, search, ask and read a scanned invoice ([workflow](.github/workflows/local-setup.yml)).

### With your own Supabase project

Copy `.env.example` to `.env` and fill it in. As soon as `DATABASE_URL` is set, the demo database, files, accounts and local language model above are not used.

| Setting | What it is |
| --- | --- |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `DATABASE_URL` | Your Supabase project |
| `ANALYTICS_DATABASE_URL` | A read-only login for sales questions, see [the script](scripts/provision_commerce_analytics_reader.sql) |
| `GROQ_API_KEY` | Key for the language models |
| `AUTH_SECRET_KEY`, `INTERNAL_SERVICE_TOKEN` | Two different random secrets of at least 32 characters |
| `DEMO_..._PASSWORD` | A password for each demo account |

```bash
export DATABASE_URL="<the same value as in .env>"
npx supabase db push --db-url "$DATABASE_URL"
docker compose up -d --build --wait --wait-timeout 1800
```

The [deployment guide](docs/deployment-guide.md) covers running without Docker, the web page on Vercel and troubleshooting. Never commit `.env`.

## Repository

| Path | What is inside |
| --- | --- |
| [src/app/](src/app/) | API, sign-in and the web workspace |
| [src/core/](src/core/) | Chunking, embeddings, search, reranking and agents |
| [src/document_processing/](src/document_processing/) | Parsing, OCR and invoice extraction |
| [supabase/](supabase/) | Database migrations |
| [docker/](docker/) | One Dockerfile per service |
| [evaluation/](evaluation/) · [artifacts/](artifacts/) | Benchmark scripts and their results |
| [tests/](tests/) · [tools/](tools/) · [scripts/](scripts/) | Tests, command-line tools and operations |

More to read: [user guide](docs/user-guide.md) · [deployment](docs/deployment-guide.md) · [document processing](src/document_processing/docs/document-processing.md) · [invoices](src/document_processing/docs/invoice-pipeline.md) · [search and roles](docs/technical/retrieval-rbac.md) · [agents](docs/technical/agent-orchestration-implementation.md)

## Team

| Member | Work |
| --- | --- |
| **Lê Trọng Nhân**, team leader | Project integration, document parsing and OCR, small reranker |
| **Nguyễn Hoàng Gia Huy** | Chunking, embeddings, search and Knowledge Agent, small embedding, tests on office documents |
| **Nông Quốc An** | Web interface and deployment, public baselines, tests on other data |

Supervisors: Nguyễn Xuân Huy and Nguyễn Trọng Tài.

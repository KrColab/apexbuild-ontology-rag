# 🏗️ ApexBuild — Hybrid Ontology-Enhanced RAG System

[![CI](https://github.com/KrColab/apexbuild-ontology-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/KrColab/apexbuild-ontology-rag/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Ollama](https://img.shields.io/badge/Ollama-Local%20LLM-black.svg?logo=ollama&logoColor=white)](https://ollama.ai/)
[![OWL](https://img.shields.io/badge/Ontology-OWL%202%20%2F%20RDF-green.svg)](https://www.w3.org/OWL/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg?logo=docker&logoColor=white)](Dockerfile)

An on-premise **Hybrid Ontology-Enhanced Retrieval-Augmented Generation (RAG)** platform combining a formal **OWL 2 construction domain ontology** (50 classes, 12 properties) with **10 multi-page technical PDF documents**, a hardened **FastAPI + SSE** backend, a dependency-free **HTML5 / CSS3 / Vanilla JS** interface (with side-by-side model benchmarking), and local LLM inference via **Ollama** (`qwen2.5:7b`, `qwen2.5:3b`, `llama3.2:3b`).

---

## Table of Contents

- [Project Overview](#project-overview)
- [Why Hybrid Ontology-RAG?](#why-hybrid-ontology-rag)
- [System Architecture](#system-architecture)
- [Retrieval, Ablation & Guardrail Benchmark](#retrieval-ablation--guardrail-benchmark)
- [Security & Privacy Design](#security--privacy-design)
- [Knowledge Base Overview (`./PDF/`)](#knowledge-base-overview-pdf)
- [Repository Structure](#repository-structure)
- [Quick Start (Docker & Local)](#quick-start-docker--local)
- [Testing, Linting & Evaluation](#testing-linting--evaluation)
- [Web UI Overview](#web-ui-overview)
- [License](#license)

---

## Project Overview

Standard vector-only RAG pipelines index unstructured text chunks and rely purely on lexical or embedding similarity. When queries require formal logical reasoning—such as class inheritance, universal restrictions, or disjointness constraints (e.g., *"Why can a `WoodenHouse` not use `Concrete`?"* or *"What is the formal difference between `Electrician` and `Plumber`?"*)—pure vector search often retrieves incomplete context or hallucinates.

**ApexBuild Ontology-RAG** bridges symbolic knowledge representation and statistical retrieval:
1. **Formal OWL Ontology ([`ontology/construction_company.owl`](ontology/construction_company.owl)):** 50 classes and 12 object/datatype properties with transitive `rdfs:subClassOf` hierarchies, existential/universal `owl:Restriction` axioms, `owl:disjointWith` constraints, `owl:inverseOf` properties, and `owl:equivalentClass` definitions.
2. **10 Technical PDF Documents ([`PDF/`](PDF/)):** 23 pages of specifications, budgets, personnel matrices, heavy machinery registries, supplier SLAs, and construction phase workflows.
3. **Private Local Inference (Ollama):** Zero-cloud, air-gap-compatible generation via local Ollama endpoints (`qwen2.5:7b`, `qwen2.5:3b`, `llama3.2:3b`) with side-by-side model comparison, source citations, and deterministic out-of-domain refusal.

---

## Why Hybrid Ontology-RAG?

```text
┌────────────────────────────────────────┐      ┌────────────────────────────────────────┐
│        Standard Vector-Only RAG        │      │      ApexBuild Hybrid Ontology-RAG     │
├────────────────────────────────────────┤      ├────────────────────────────────────────┤
│ • Matches surface text similarity only │      │ • Dual TF-IDF + RRF + OWL graph fusion │
│ • Blind to disjointness constraints    │      │ • Enforces disjoint axioms (Wood/Conc.)│
│ • Misses transitive class inheritance  │      │ • Expands queries across OWL ancestors │
│ • Ignores formal property restrictions │      │ • Materializes OWL axioms into context │
│ • Prone to out-of-domain hallucination │      │ • Empty-Context Guardrail + XML escape │
└────────────────────────────────────────┘      └────────────────────────────────────────┘
```

---

## System Architecture

```mermaid
flowchart TD
    subgraph DataSources["1. Knowledge Sources"]
        OWL["OWL Ontology\n(ontology/construction_company.owl)\n50 Classes · 12 Properties"]
        PDFs["Technical Corpus (./PDF/)\n10 Multi-Page PDFs\n(23 Pages, Tables & Specs)"]
    end

    subgraph Indexing["2. Ingestion & Hybrid Indexing (ontology_parser.py + rag_engine.py)"]
        Parser["RDF/XML Parser & Verbalizer\n62 OWL Chunks · 162 Regex Patterns \\b...\\b"]
        Chunker["PDF Page Chunker (PyMuPDF)\n76 Chunks (850 chars, 150 overlap)"]
        Tagging["Ontology Entity Tagging\n+ Transitive Superclass Expansion"]
        VecStore[("Dual TF-IDF + Graph Index\nWord 1-2 grams + Char 3-5 grams")]
    end

    subgraph Retrieval["3. Two-Stage Retrieval & Guardrail"]
        Query["User Query (EN)\n+ Follow-Up Entity Carry-Over"]
        Stage1["Stage 1: Dual TF-IDF + RRF (k=60)\n+ OWL Graph Expansion"]
        Stage2["Stage 2: Keyword Reranking\n+ Relevance Thresholds (0.08 / 0.12)"]
        Guard{"has_relevant_context?"}
        Refusal["Deterministic Refusal\nNO_CONTEXT_RESPONSE (No LLM Call)"]
        Prompt["XML-Escaped Prompt Builder\n& Token Budget Trimming"]
    end

    subgraph Serving["4. Hardened API (server.py) & UI (frontend/)"]
        API["FastAPI + SSE + Security Middleware\n/api/chat · /api/chat/compare · /api/health"]
        LLM["On-Premise Ollama (OLLAMA_HOST)\nqwen2.5:7b · qwen2.5:3b · llama3.2:3b"]
        UI["HTML5 / CSS3 / Vanilla JS\nChat · Compare · PDF & OWL Explorers"]
    end

    OWL --> Parser --> VecStore
    PDFs --> Chunker --> Tagging --> VecStore

    Query --> Stage1 --> Stage2 --> Guard
    VecStore --> Stage1
    Guard -- "No (Out-of-Domain)" --> Refusal --> API
    Guard -- "Yes" --> Prompt --> LLM --> API --> UI
```

---

## Retrieval, Ablation & Guardrail Benchmark

The offline evaluation harness ([`scripts/evaluate_retrieval.py`](scripts/evaluate_retrieval.py)) benchmarks `HybridOntologyRAG` without requiring a running Ollama server across three distinct tracks—separating deterministic smoke checks from harder paraphrased multi-hop ablation and adversarial guardrail testing:

### 1. Regression & Smoke Suite ([`docs/evaluation_questions.md`](docs/evaluation_questions.md))
Verifies the 9 documented in-domain queries (`Q1–Q9`) and 1 out-of-domain guardrail check (`Q10`) over the synthetic 10-document corpus (`62` OWL axioms, `76` PDF chunks; index build time `415.3 ms`):
- **PDF Hit@5:** `9 / 9` (`100.0%`) · **OWL Hit@6:** `9 / 9` (`100.0%`) · **OOD Guardrail:** `1 / 1` (`100.0%`)

### 2. Paraphrased & Multi-Hop Ablation (`OWL OFF` vs. `OWL ON`)
Evaluates 12 natural-language paraphrased queries from [`docs/benchmark_suite.json`](docs/benchmark_suite.json) where **exact CamelCase OWL identifiers are omitted** (e.g., *"timber cottages"* / *"Portland cement"* instead of `WoodenHouse` / `Concrete`, *"pipefitters"* instead of `Plumber`):

| Metric | Baseline (`OWL OFF`) | Hybrid (`OWL ON`) | Delta |
|---|---:|---:|---:|
| **PDF Hit@5** | `91.7%` | `100.0%` | **+8.3%** |
| **PDF MRR@5** | `0.819` | `0.917` | **+0.097** |
| **Multi-Hop PDF Recall@5** | `87.5%` | `95.8%` | **+8.3%** |
| **OWL Entity Recall@6** | `8.8%` | `51.0%` | **+42.2%** |
| **Mean Retrieval Latency** | `4.3 ms` | `4.3 ms` | **`-0.0 ms`** |

### 3. Guardrail Evaluation (Pure OOD vs. Near-Domain Adversarial)
Evaluates 5 pure off-topic queries (`OOD-1..OOD-5`) alongside 5 near-domain unanswerable probes (`ADV-1..ADV-5`, e.g., Slovak mortgage rates, Skanska CEO dividend, ApexBuild ISO 27001 serial number):

| Probe Category | Abstention Rate | Latency (Mean / p95 across 20 queries) |
|---|---:|---:|
| **Pure Out-of-Domain (`OOD-1..5`)** | `5 / 5` (`100.0%`) | `4.37 ms` / `5.41 ms` |
| **Near-Domain Adversarial (`ADV-1..5`)** | `1 / 5` (`20.0%`) | — |
| **Combined Guardrail Accuracy** | `6 / 10` (`60.0%`) | — |

> [!NOTE]
> **Honest Scope & Architectural Trade-Off:** Because the corpus is a small synthetic domain (76 chunks) and Track 1 queries use explicit domain terms, `100%` on Track 1 is strictly a regression check—not a claim of general ML accuracy. Track 2 demonstrates the measurable ranking and multi-hop recall lift from OWL graph expansion (`+0.097` MRR, `+42.2%` OWL recall) at negligible latency cost. Track 3 highlights a well-known RAG boundary: lexical/graph retrieval thresholds cleanly reject off-topic queries (`5/5`), whereas near-domain unanswerable queries (`ADV-1..4`) share vocabulary (`"ApexBuild"`, `"residential"`, `"2025"`) and therefore rely on the **second defense layer** (strict XML system-prompt grounding requiring explicit citations or refusal) rather than retrieval thresholding alone. Adding a cross-encoder / NLI abstention verifier is a natural next step for high-stakes deployments.

---

## Security & Privacy Design

Designed for sensitive enterprise and on-premise deployments where internal documents must never leave controlled infrastructure:

- **100% On-Premise / Air-Gapped Execution:** All indexing, ontology reasoning, and LLM inference run locally against `OLLAMA_HOST` (`http://localhost:11434` by default). The frontend ships zero external CDNs, tracking scripts, or third-party fonts.
- **XML Prompt-Injection Defense:** Prompts separate system rules from untrusted data via `<owl_context>`, `<pdf_context>`, and `<user_question>` tags. `escape_xml_delimiters()` in [`rag_engine.py`](rag_engine.py) escapes `<` and `>` across both user queries and retrieved OWL/PDF chunks so neither user input nor document contents can close delimiter tags or inject synthetic `<system>` blocks.
- **Empty-Context Guardrail:** Queries falling below retrieval thresholds (`min_pdf_score = 0.08`, `min_owl_score = 0.12`) or exhibiting single-word incidental collisions without ontology support are rejected deterministically with `NO_CONTEXT_RESPONSE` before invoking the LLM.
- **Strict API Input Validation & Path-Traversal Defense:** Pydantic models enforce bounded input lengths (`query` `1..2000` chars, bounded history and system prompt) in [`server.py`](server.py). `GET /api/pdfs/{filename}` blocks path separators (`/` and `\`), `..`, and null bytes (`400 Bad Request`) and enforces an exact-match allowlist against indexed PDF filenames (`404 Not Found`).
- **HTTP Security Headers Middleware:** Every HTTP response includes `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, and a restrictive `Content-Security-Policy` on application routes.
- **Frontend XSS Mitigation:** [`frontend/app.js`](frontend/app.js) strips null bytes, runs `escapeHtml()` before converting Markdown subsets (`**bold**`, `` `code` ``, fenced blocks), avoids markdown `<a href>` link rendering, and coerces numeric telemetry fields.
- **Hardened Container Runtime:** [`Dockerfile`](Dockerfile) builds from `python:3.13-slim`, runs as a dedicated non-root user (`appuser`), defines a native `HEALTHCHECK` against `/api/health`, and pairs with `no-new-privileges:true` in [`docker-compose.yml`](docker-compose.yml).

---

## Knowledge Base Overview (`./PDF/`)

All 10 technical PDFs are generated deterministically by [`scripts/generate_pdfs.py`](scripts/generate_pdfs.py) and aligned with [`ontology/construction_company.owl`](ontology/construction_company.owl):

| Document | Pages | Key Domain Topics | Aligned OWL Classes & Properties |
|---|---|---|---|
| `01_company_profile_and_organization.pdf` | 3 | Company profile, divisions, revenue, clients (`CUST-101`–`105`), periods | `ConstructionCompany`, `Customer`, `Employee`, `ManagementRole`, `ProjectPeriod` |
| `02_employee_roles_and_safety_manual.pdf` | 3 | Competency matrix, `Electrician` vs. `Plumber` scope, HSE rules | `SiteManager`, `Architect`, `Designer`, `ManualWorker`, `Electrician`, `Plumber`, `worksOn` |
| `03_residential_projects_catalog.pdf` | 2 | Residential builds, `FamilyHouseExample` (2026), `WoodenHouse` CLT | `ResidentialProject`, `FamilyHouse`, `FamilyHouseExample`, `WoodenHouse`, `ModernProject` |
| `04_eurovea_tower_and_apartments.pdf` | 2 | `EuroveaTower` case study (2023, 168 m, 46 floors), C60/75 concrete, €115M | `ApartmentBuilding`, `EuroveaTower`, `FamousProject`, `Concrete`, `Crane`, `usesMaterial` |
| `05_commercial_and_office_buildings.pdf` | 2 | Commercial offices, architects, `EmpireStateBuilding` (1931) comparison | `CommercialProject`, `OfficeBuilding`, `EmpireStateBuilding`, `HistoricalProject`, `Steel` |
| `06_industrial_and_reconstruction_projects.pdf` | 2 | Industrial plants, `Reconstruction` hierarchy, `FutureProject` (2027–2029) | `IndustrialProject`, `Reconstruction`, `MidCenturyProject`, `FutureProject`, `BuildingProject` |
| `07_construction_materials_specification.pdf` | 2 | Standards for 6 material subclasses and `owl:disjointWith` constraints | `Material`, `Concrete`, `Brick`, `Steel`, `Wood`, `Insulation`, `Glass`, `owl:disjointWith` |
| `08_suppliers_and_procurement_policy.pdf` | 2 | Approved supplier registry (`SUP-01`–`06`) and 60/90-min fresh concrete SLA | `Supplier`, `Material`, `Concrete`, `suppliesMaterial` |
| `09_heavy_machinery_fleet_and_operations.pdf` | 2 | Machinery fleet (`EXC-01`–`TRK-01`), `owl:inverseOf`, crane wind limits | `ConstructionMachine`, `Excavator`, `Crane`, `Loader`, `Truck`, `belongsToProject` |
| `10_construction_phases_and_workflows.pdf` | 3 | Four construction stages and Quality Gates (`QG-1`–`QG-4`) | `ConstructionPhase`, `Planning`, `Foundation`, `StructuralWork`, `FinishingWork` |

---

## Repository Structure

```text
├── .github/workflows/ci.yml       # GitHub Actions CI (ruff check + pytest)
├── PDF/                           # 10 domain-aligned technical PDFs (23 pages)
├── docs/
│   ├── benchmark_suite.json       # Paraphrased ablation & adversarial OOD probes
│   └── evaluation_questions.md    # 10 documented evaluation & guardrail scenarios
├── frontend/
│   ├── index.html                 # Single-page Chat, Compare, PDF & OWL UI
│   ├── styles.css                 # Responsive Dark/Light theme styling
│   └── app.js                     # SSE streaming client & XSS-safe renderer
├── ontology/
│   └── construction_company.owl   # Formal OWL 2 RDF/XML ontology (50 classes, 12 properties)
├── scripts/
│   ├── evaluate_retrieval.py      # Offline retrieval & guardrail benchmark script
│   └── generate_pdfs.py           # Deterministic PDF corpus generator
├── tests/
│   ├── conftest.py                # Session fixtures (runs offline without Ollama)
│   ├── test_api.py                # FastAPI endpoints, headers, validation & path traversal
│   ├── test_ontology.py           # OWL parsing, inheritance, disjointness & word boundaries
│   └── test_rag_engine.py         # XML escaping, guardrail & token budget tests
├── .dockerignore                  # Container build exclusions
├── .env.example                   # Environment variable template (OLLAMA_HOST, PORT)
├── .gitignore                     # Python, macOS, cache & env ignores
├── Dockerfile                     # Slim non-root container with /api/health check
├── docker-compose.yml             # App + Ollama local/on-premise stack
├── LICENSE                        # MIT License
├── ontology_parser.py             # RDF/XML OWL parser, verbalizer & regex matcher
├── rag_engine.py                  # Hybrid RAG engine (Dual TF-IDF, RRF, XML escaping)
├── requirements.txt               # Production Python dependencies
├── requirements-dev.txt           # Test & lint dependencies (pytest, httpx, ruff)
└── server.py                      # FastAPI + SSE backend with security middleware
```

---

## Quick Start (Docker & Local)

### Option A: Docker Compose (Recommended for On-Premise)

```bash
git clone https://github.com/KrColab/apexbuild-ontology-rag.git
cd apexbuild-ontology-rag
cp .env.example .env

# Start FastAPI backend + Ollama container
docker compose up --build -d

# Pull recommended local models into the Ollama container
docker exec -it apexbuild-ollama ollama pull qwen2.5:7b
docker exec -it apexbuild-ollama ollama pull qwen2.5:3b
```

Verify service readiness via `/api/health`:

```bash
curl http://localhost:8000/api/health
```

### Option B: Local Python Virtual Environment

1. Install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. Install [Ollama](https://ollama.ai/) and pull local models:
   ```bash
   ollama pull qwen2.5:7b
   ollama pull qwen2.5:3b
   ollama pull llama3.2:3b
   ```
3. Start the FastAPI server:
   ```bash
   uvicorn server:app --reload --port 8000
   ```
4. Open **[http://localhost:8000](http://localhost:8000)** (Web UI) or **[http://localhost:8000/docs](http://localhost:8000/docs)** (OpenAPI docs).

---

## Testing, Linting & Evaluation

All unit tests, API tests, and retrieval benchmarks run **100% offline without requiring a running Ollama instance**:

```bash
pip install -r requirements-dev.txt

# 1. Lint codebase
ruff check .

# 2. Run automated pytest suite (ontology, XML escaping, guardrail, FastAPI security)
pytest -v

# 3. Run retrieval & guardrail benchmark against docs/evaluation_questions.md
python3 scripts/evaluate_retrieval.py
```

---

## Web UI Overview

The standalone frontend ([`frontend/index.html`](frontend/index.html)) provides three interactive workspaces plus live hyperparameter controls:

```text
┌──────────────────────────┬─────────────────────────────────────────────────────────┐
│ ApexBuild RAG            │ [Model: qwen2.5:7b] [Temp: 0.10] [Ctx: 8k] [10 PDFs]    │
├──────────────────────────┼─────────────────────────────────────────────────────────┤
│ * AI Chat Assistant      │                                                         │
│ * PDF Documents (10)     │   Streaming Ontology-Grounded Response (SSE)            │
│ * OWL Ontology (50)      │   ┌─────────────────────────────────────────────────┐   │
│                          │   │ View Sources & Ontology Context                 │   │
│ [ ] Compare 2 Models     │   │ [PDF Sources] [OWL Ontology Rules] [Reasoning]  │   │
│ Temperature: 0.10        │   └─────────────────────────────────────────────────┘   │
│ Top-K PDF: 5 | OWL: 6    │                                                         │
│ Threshold: 0.08          │   Side-by-Side Compare Mode: Model A vs. Model B        │
│ [ Rebuild Vector Index ] │   (Shared retrieval context, tok/s & citation badges)   │
└──────────────────────────┴─────────────────────────────────────────────────────────┘
```

- **AI Chat Assistant:** Real-time SSE token streaming, Dark/Light theme toggle, multi-turn entity carry-over, and an expandable **Sources & Ontology Context** drawer displaying PDF scores, OWL axioms, and reasoning paths.
- **Side-by-Side Compare Mode:** Evaluates two local models sequentially over identical retrieved context, reporting generation time, `~tok/s`, and PDF/OWL citation compliance.
- **PDF & OWL Explorers:** Inspect per-page PDF chunks with linked ontology tags and search all 50 OWL classes and 12 properties interactively.

---

## License

This project is licensed under the [MIT License](LICENSE).

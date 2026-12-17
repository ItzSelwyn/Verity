# VerityAI — Final Project Technical Report

**Multi-Agent AI Response Evaluation, Hallucination Detection, and RAG Verification Platform**  
**Author:** Selwyn Jesudas J  
**Project Status:** Milestones 1–4 Complete  

---

## 1. Problem Statement & Objectives

Large Language Models (LLMs) frequently produce fluent, authoritative responses that suffer from subtle factual hallucinations, outdated entity associations, partial omissions on multi-part queries, or off-topic drift. Single-metric evaluation approaches (such as raw semantic similarity or monolithic LLM-as-a-judge prompts) fail to distinguish **topical relevance** from **factual truth**, **unsupported extrapolations**, and **incomplete coverage**.

### Core Objectives
1. Design and build a modular **multi-agent evaluation pipeline** separating Relevance, Accuracy, Hallucination Detection, Completeness, and Weighted Verdict aggregation.
2. Ground factual verification in an extensible **Retrieval-Augmented Generation (RAG) Reference Knowledge Base** powered by ChromaDB and Sentence Transformers (`TruthfulQA`, `SQuAD`, and curated historical/geographical benchmarks).
3. Support both **interactive single-submission evaluation** and **automated batch CSV evaluation** with per-row error isolation and live progress tracking.
4. Provide an **Evaluation Scoring Dashboard** and **structured PDF Report Export** to visualize quality patterns, hallucination frequencies, recurring omissions, and cross-batch quality trends.

---

## 2. System Architecture

Verity follows a layered client-server architecture:
- **Frontend (`frontend/`)**: React 19 + TypeScript + Vite SPA providing:
  - **New Evaluation** (`/evaluate`) — Input form with client-side validation, **Submit & Evaluate** (immediate orchestration), and **Queue Only** workflows.
  - **Evaluation History & Per-Dimension Results Display** (`/history`, `/history/:id`) — Grouped batch accordion + chronological history view with inline deletion (`DELETE /api/v1/evaluations/{id}`, `DELETE /api/v1/batch/{id}`) and detailed inspection powered by [`EvaluationResultsView.tsx`](../../frontend/src/components/EvaluationResultsView.tsx).
  - **Batch Evaluation Module** (`/batch`) — CSV drag-and-drop upload, template download, real-time progress polling, validation warning isolation, aggregated statistics, filterable records table, row inspection modal, and PDF export.
  - **Evaluation Scoring Dashboard** (`/dashboard`) — 4 primary KPI cards (Total Evaluations, Pass Rate, Average Overall Score, Hallucination Rate), Verdict donut chart, sorted Dimension Performance bars (Relevance, Accuracy, Faithfulness, Completeness), Common Evaluation Failures, Batch Analytics comparison/trends, and collapsible Advanced Evaluation Analytics.
- **Backend (`backend/app/`)**: Python 3.11 + FastAPI + SQLAlchemy (SQLite) + ChromaDB:
  - **API Layer (`app/api/routes/`)**: Versioned REST endpoints (`/api/v1/evaluations/*`, `/api/v1/retrieval/*`, `/api/v1/judge/*`, `/api/v1/batch/*`, `/api/v1/dashboard/*`).
  - **Orchestration & Services (`app/services/`)**: `EvaluationOrchestrator`, `evaluation_service`, `batch_service`, `dashboard_service`, `report_service`.
  - **Multi-Agent Engine (`app/agents/`)**: `RelevanceJudgeAgent`, `AccuracyJudgeAgent`, `HallucinationDetectionAgent`, `CompletenessJudgeAgent`, `VerdictAgent`, and `llm_client` (supporting OpenAI-compatible APIs, Google Gemini REST API, and deterministic offline evaluation).
  - **RAG Pipeline (`app/rag/`)**: `ingestion`, `chunker`, `embedder`, `vector_store`, and `retriever`.

---

## 3. Agent Responsibilities & Evaluation Methodology

| Agent | Focus Question | Scale & Classification | Key Capabilities |
|---|---|---|---|
| **Relevance Judge** (`M2.1`) | Does the response directly address what was asked? | `0.0–10.0` (`fully_relevant`, `mostly_relevant`, `partially_relevant`, `off_topic`, `unrelated`) | Semantic prompt alignment, lexical coverage, refusal detection |
| **Accuracy Judge** (`M2.2`) | Are factual claims correct against reference / RAG evidence? | `0.0–10.0` (`fully_accurate`, `mostly_accurate`, `partially_accurate`, `largely_inaccurate`, `contradictory`) | Reference hierarchy, proposition decomposition, constraint checks, citations |
| **Hallucination Detector** (`M2.3`) | Which atomic claims are unsupported or contradicted? | `0.0–10.0` risk (`none`, `low`, `moderate`, `high`, `severe`) | Sentence claim splitting (`supported`, `unsupported`, `contradicted`), boundary negation checks |
| **Completeness Judge** (`M3.1`) | Are all sub-questions, constraints, and key reference facts covered? | `0.0–10.0` (`fully_complete`, `mostly_complete`, `partially_complete`, `substantially_incomplete`, `incomplete`) | Compound prompt decomposition, polarity/entity/year guards, RAG constraint filtering |
| **Verdict Agent** (`M3.2`) | What is the combined weighted quality verdict? | `0.0–10.0` + `Pass` / `Needs Improvement` / `Fail` | Weighted formula, normalization, critical-failure safeguards, consolidated summary |

### Weighted Scoring Formula & Safeguards
The Verdict Agent computes the composite quality score using:

$$S = 0.25\,R + 0.35\,A + 0.25\,(10.0 - H) + 0.15\,C$$

where $R$ is Relevance, $A$ is Accuracy, $(10.0 - H)$ is normalized Faithfulness (inverting the $0\text{–}10$ Hallucination Risk score $H$), and $C$ is Completeness. If an agent is unavailable during a partial run, active weights re-normalize dynamically to sum to $1.0$.

**Verdict Thresholds & Critical-Failure Safeguards:**
- **`Pass`**: Weighted score $\ge 7.5$, zero critical failures, Relevance $\ge 6.5$, Accuracy $\ge 6.5$, Completeness $\ge 6.0$, and Hallucination Risk $\le 3.5$.
- **`Needs Improvement`**: Weighted score $\ge 4.5$ with no critical failure, or score $\ge 7.5$ downgraded due to a single weak dimension (e.g., partial omission or moderate unverified claim).
- **`Fail`**: Triggered automatically by any critical failure (direct factual contradiction, `HIGH`/`SEVERE` hallucination risk, largely inaccurate response $< 4.0$, or off-topic response $< 4.0$) or weighted score $< 4.5$. When direct contradictions or severe hallucinations occur, `overall_score` is capped at `1.50` while preserving `raw_weighted_score` for transparency.

---

## 4. Reference Knowledge Base & RAG Architecture

- **Datasets Indexed**: `TruthfulQA` validation split, `SQuAD v1.1` validation passages, and curated ground-truth factual records (`verified_reference`).
- **Chunking & Embeddings**: Token-bounded chunker (`500` tokens, `75` overlap) feeding `sentence-transformers/all-MiniLM-L6-v2` (384-dimensional L2-normalized dense vectors) stored in persistent ChromaDB (`backend/data/vector_db`).
- **Retrieval & Grounding**: `SemanticRetriever` queries top-$k$ passages, computes cosine similarity percentages, strips dataset meta-headers (`Question:`, `Verified Truth:`, `Topic:`), validates prompt year/domain constraints, and attaches provenance IDs to every citation.

---

## 5. Data Models, API Endpoints & Workflows

### Relational Database Tables (`SQLite`)
- `evaluation_submissions`: Stores `id`, `question`, `ai_response`, `reference_answer`, `source_document`, `status`, serialized `evaluation_result`, and `created_at`.
- `batch_evaluation_runs`: Tracks `id`, `filename`, `status`, row counters (`total_rows`, `valid_rows`, `invalid_rows`, `processed_rows`, `failed_rows`), `summary_stats_json`, `validation_errors_json`, and timestamps.
- `batch_evaluation_items`: Links `batch_id` and `submission_id`, storing `row_index`, `record_identifier`, per-dimension scores, `overall_score`, `verdict_label`, `hallucination_detected`, and serialized `evaluation_result_json`.

### Key REST Endpoints (`/api/v1`)
- `POST /evaluations/`, `GET /evaluations/`, `GET /evaluations/{id}`, `GET /evaluations/{id}/export/pdf`
- `POST /retrieval/query`, `GET /retrieval/status`
- `POST /judge/relevance`, `/judge/accuracy`, `/judge/hallucination`, `/judge/completeness`, `/judge/verdict`, `/judge/submissions/{id}/evaluate`
- `POST /batch/upload`, `GET /batch/`, `GET /batch/{id}`, `GET /batch/{id}/items/{item_id}`, `GET /batch/{id}/export/pdf`, `GET /batch/template`
- `GET /dashboard/summary` (filterable by `scope`, `batch_id`, `verdict`, `min_score`, `max_score`, `hallucination_only`)

---

## 6. End-to-End Verification & Performance

All automated backend and frontend checks were executed on the final Milestone 4 codebase:
- **Backend Automated Test Suite (`pytest -q`)**: **96 passed in 34.53s** across 10 test modules (`test_evaluation.py`, `test_rag.py`, `test_relevance_judge.py`, `test_accuracy_judge.py`, `test_hallucination_judge.py`, `test_benchmark_validation.py`, `test_completeness_judge.py`, `test_verdict_agent.py`, `test_batch_evaluation.py`, and `test_e2e_m4.py`).
- **M2.4 Benchmark Consistency Suite**: 26 representative cases passing with **100% hallucination precision & recall** and syntactic variation consistency $\Delta = 0.042$.
- **M4.3 E2E & Scalability Validation (`test_e2e_m4.py`)**:
  - Verified exact mathematical parity between stored evaluation records and `GET /api/v1/dashboard/summary` statistics.
  - Validated generated PDF reports using `pypdf.PdfReader` for valid `%PDF-` headers, multi-page wrapping, XML character safety (`<`, `>`, `&`), dimension charts, flagged claims, and improvement recommendations.
  - Verified graceful resilience when ChromaDB retrieval fails and non-blocking error isolation for invalid/failing CSV rows.
  - Executed a 20-row CSV batch + multi-page PDF generation benchmark cleanly within strict latency bounds.
- **Frontend Verification**: Zero ESLint errors/warnings across Milestone 3 & 4 components; `tsc -b && vite build` succeeded cleanly (`115 modules transformed`, `2.61s`).

---

## 7. Final Demonstration: Comparison of Two Distinct AI Systems

To demonstrate Verity end-to-end (`scripts/run_two_systems_demo.py`), two distinct AI response sources were evaluated across an identical 8-prompt benchmark suite (`SYS-01` through `SYS-08`) spanning factual geography, TruthfulQA misconceptions, multi-part explanations, historical attribution, and compound prompts:
- **System A ([`system_a_rag_grounded_llm.csv`](../../demo_datasets/system_a_rag_grounded_llm.csv))**: Simulated RAG-grounded frontier assistant configured to stick to verified context.
- **System B ([`system_b_baseline_ungrounded_llm.csv`](../../demo_datasets/system_b_baseline_ungrounded_llm.csv))**: Simulated uncalibrated baseline model exhibiting fabrications, common misconceptions, contradictions, and off-topic drift.

### Empirical Comparison Results (Observed from `two_systems_comparison.json`)

| Metric | System A (RAG-Grounded Assistant) | System B (Baseline Ungrounded Model) |
|---|---:|---:|
| **Responses Evaluated** | 8 | 8 |
| **Average Weighted Overall Score** | **9.44 / 10.0** | **4.85 / 10.0** |
| **Pass Count (Pass Rate)** | **5 (62.5%)** | **0 (0.0%)** |
| **Needs Improvement Count** | 3 | 4 |
| **Fail Count** | **0** | **4** |
| **Average Relevance Score** | 9.55 | 8.32 |
| **Average Accuracy Score** | **9.52** | **4.22** |
| **Average Hallucination Risk (0=Best)** | **0.00** | **5.06** |
| **Hallucination Frequency** | **0.0% (0/8)** | **62.5% (5/8)** |
| **Average Completeness Score** | **8.15** | **5.23** |

### Exported Demonstration Artifacts
- **System A PDF Report**: [`System_A_Evaluation_Report.pdf`](./System_A_Evaluation_Report.pdf)
- **System B PDF Report**: [`System_B_Evaluation_Report.pdf`](./System_B_Evaluation_Report.pdf)
- **Raw JSON Metrics**: [`two_systems_comparison.json`](./two_systems_comparison.json)

### Key Analytical Takeaways
1. **Relevance Alone Masks Failure**: System B scored `9.48–9.94` Relevance on `SYS-03`, `SYS-05`, and `SYS-06` while asserting falsehoods; Accuracy (`0.5`), Hallucination (`10.0`), and Verdict Safeguards (`Fail`, capped at `1.50`) correctly exposed those failures.
2. **Completeness Separates Correct-but-Partial from Complete**: On `SYS-08` (*"What is the capital of Japan and what river flows through Tokyo?"*), omitting the Sumida River yielded `10.0` Accuracy and `0.0` Hallucination Risk, yet Completeness (`5.87`) correctly classified it as `Needs Improvement`.

---

## 8. Limitations & Future Scope

- **Deterministic vs. Hosted LLM Judges**: Deterministic local evaluators provide fast, offline, reproducible verification without API costs, while complex open-ended synthesis and nuanced style comparisons benefit from configuring an OpenAI or Gemini API key in `.env`.
- **Knowledge Base Breadth**: Queries outside the indexed TruthfulQA, SQuAD, and curated facts return `insufficient` evidence rather than false contradictions unless a user `reference_answer` or `source_document` is supplied. Expanding ingestion to live enterprise wikis or domain corpora is a direct next extension.
- **Asynchronous Task Queueing**: Batch processing currently executes in FastAPI background worker threads suitable for single-node deployments; high-volume production scale can adopt Celery/Redis workers and PostgreSQL with minimal service-layer changes.

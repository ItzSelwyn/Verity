# Milestone 4 Architecture — Evaluation Scoring Dashboard & PDF Report Export

## 1. Evaluation Scoring Dashboard (M4.1)

The Evaluation Scoring Dashboard aggregates structured outputs stored in SQLite (`evaluation_submissions`, `batch_evaluation_runs`, and `batch_evaluation_items`) without double-counting batch-linked submissions.

### Backend Endpoint
- **`GET /api/v1/dashboard/summary`** (`backend/app/api/routes/dashboard.py`, `backend/app/services/dashboard_service.py`)
- Supported filters:
  - `scope`: `all` | `single` | `batch`
  - `batch_id`: Filter metrics and drill-down rows to a specific CSV batch run
  - `verdict`: `Pass` | `Needs Improvement` | `Fail`
  - `min_score` / `max_score`: `0.0` to `10.0`
  - `hallucination_only`: `true` to isolate flagged hallucination responses

### Metrics & Calculation Methodology
1. **Four Primary KPIs**: Total Evaluations (`n`), Pass Rate (`%` + count), Average Overall Score (`2dp`), and Response-Level Hallucination Rate (`%` + count).
2. **Verdict Rates & Counts**: Total evaluated count, `Pass`, `Needs Improvement`, and `Fail` counts and percentages across the active filter set.
3. **Dimension Performance & Band Distributions**: Mean scores sorted highest-to-lowest for Relevance, Accuracy, Faithfulness (`10.0 - Hallucination Risk`), and Completeness (`0–10` progress bars); 4-band distributions (`0.0–3.9 Critical`, `4.0–6.9 Moderate`, `7.0–8.9 Strong`, `9.0–10.0 Excellent`) reside inside **Advanced Evaluation Analytics**.
4. **Advanced Telemetry (Hallucination & Completeness)**: Claim-level verification counts (`supported`, `unsupported`, `contradicted`), unsupported claim rate (`%`), severity distribution, aspect-level coverage (`addressed`, `partially_addressed`, `missing`), and top recurring omitted aspects.
5. **Batch Analytics & Trends**: Chronological `batch_trends` table (with trend line chart rendered when `>= 3` batches exist) tracking average score, pass rate, and hallucination frequency across batch uploads.
6. **Common Evaluation Failures**: Ranked horizontal bars showing frequent failure reasons with links to **Evaluation History** (`/history`) for record inspection.

---

## 2. Evaluation Report Export (M4.2)

PDF generation is implemented via ReportLab (`backend/app/services/report_service.py`) directly from persisted evaluation records, guaranteeing strict consistency between dashboard analytics and exported documents.

### Export Endpoints
- **Batch Report Export**: `GET /api/v1/batch/{batch_id}/export/pdf`
- **Single Evaluation Export**: `GET /api/v1/evaluations/{submission_id}/export/pdf`

### Standardized Batch PDF Structure
1. **Header & Metadata**: Batch ID, source CSV filename, run status, and UTC generation timestamp.
2. **Executive KPI Summary Table**: Total/valid/invalid rows, evaluated records, average weighted score, hallucination frequency, verdict breakdown (`Pass` / `Needs Improvement` / `Fail`), and dimension averages.
3. **Vector Dimension Performance Chart**: Horizontal 0–10 bar chart for Relevance, Accuracy, Faithfulness, Completeness, and Weighted Overall Score.
4. **Automated Improvement Recommendations**: Data-driven guidance prioritized by observed factual contradictions, unsupported claims, completeness omissions, and off-topic responses.
5. **Batch Overview Table**: Row-level summary with all 4 dimension scores, weighted overall score, and final verdict.
6. **Detailed Per-Response Breakdown**: Full question, AI response, reference answer, per-dimension reasoning table, consolidated Verdict Agent summary (noting critical-failure score caps when applied), flagged hallucinated/unsupported claims, omitted completeness aspects, and ground-truth citations with XML-safe text wrapping and automatic page breaks.

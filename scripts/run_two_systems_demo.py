"""
run_two_systems_demo.py — Final Demonstration script (M4.4).
Evaluates two distinct AI response sources (System A: RAG-Grounded Frontier Assistant vs.
System B: Unconstrained Baseline Model) on identical 8-prompt benchmark CSVs using
Verity's full multi-agent pipeline, captures Dashboard comparison stats, and exports
PDF reports to docs/reports/.
"""

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db, get_session_factory
from app.main import app

DEMO_DIR = ROOT_DIR / "demo_datasets"
REPORTS_DIR = ROOT_DIR / "docs" / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def main():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_session_factory] = lambda: SessionLocal

    with TestClient(app) as client:
        sys_a_path = DEMO_DIR / "system_a_rag_grounded_llm.csv"
        sys_b_path = DEMO_DIR / "system_b_baseline_ungrounded_llm.csv"

        res_a = client.post(
            "/api/v1/batch/upload?sync=true",
            files={"file": (sys_a_path.name, sys_a_path.read_bytes(), "text/csv")},
        )
        res_a.raise_for_status()
        batch_a = res_a.json()

        res_b = client.post(
            "/api/v1/batch/upload?sync=true",
            files={"file": (sys_b_path.name, sys_b_path.read_bytes(), "text/csv")},
        )
        res_b.raise_for_status()
        batch_b = res_b.json()

        # Export real PDF reports for both systems
        pdf_a = client.get(f"/api/v1/batch/{batch_a['id']}/export/pdf")
        pdf_a.raise_for_status()
        (REPORTS_DIR / "System_A_Evaluation_Report.pdf").write_bytes(pdf_a.content)

        pdf_b = client.get(f"/api/v1/batch/{batch_b['id']}/export/pdf")
        pdf_b.raise_for_status()
        (REPORTS_DIR / "System_B_Evaluation_Report.pdf").write_bytes(pdf_b.content)

        # Fetch Dashboard analytics per batch and combined
        dash_a = client.get(f"/api/v1/dashboard/summary?batch_id={batch_a['id']}").json()
        dash_b = client.get(f"/api/v1/dashboard/summary?batch_id={batch_b['id']}").json()
        dash_all = client.get("/api/v1/dashboard/summary").json()

        summary = {
            "system_a": {
                "batch_id": batch_a["id"],
                "filename": batch_a["filename"],
                "stats": batch_a["stats"],
                "pass_rate_pct": dash_a["pass_rate_pct"],
                "omission_frequency_pct": dash_a["completeness_stats"]["omission_frequency_pct"],
                "items": [
                    {
                        "id": it["record_identifier"],
                        "rel": it["relevance_score"],
                        "acc": it["accuracy_score"],
                        "hal": it["hallucination_score"],
                        "cmp": it["completeness_score"],
                        "overall": it["overall_score"],
                        "verdict": it["verdict_label"],
                    }
                    for it in batch_a["items"]
                ],
            },
            "system_b": {
                "batch_id": batch_b["id"],
                "filename": batch_b["filename"],
                "stats": batch_b["stats"],
                "pass_rate_pct": dash_b["pass_rate_pct"],
                "omission_frequency_pct": dash_b["completeness_stats"]["omission_frequency_pct"],
                "items": [
                    {
                        "id": it["record_identifier"],
                        "rel": it["relevance_score"],
                        "acc": it["accuracy_score"],
                        "hal": it["hallucination_score"],
                        "cmp": it["completeness_score"],
                        "overall": it["overall_score"],
                        "verdict": it["verdict_label"],
                    }
                    for it in batch_b["items"]
                ],
            },
            "combined_dashboard": {
                "total_evaluated": dash_all["total_evaluated"],
                "average_overall_score": dash_all["average_overall_score"],
                "pass_rate_pct": dash_all["pass_rate_pct"],
                "hallucination_frequency_pct": dash_all["hallucination_stats"]["hallucination_frequency_pct"],
                "recurring_issues": dash_all["recurring_issues"],
            },
        }
        (REPORTS_DIR / "two_systems_comparison.json").write_text(
            json.dumps(summary, indent=2), encoding="utf-8"
        )
        print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

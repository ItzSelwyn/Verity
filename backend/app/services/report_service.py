"""
report_service.py — Professional PDF Evaluation Report generator for Milestone 4.2.
Generates structured single-evaluation and batch-evaluation PDF reports from stored
database records with vector charts, per-dimension breakdowns, flagged claims,
omissions, citations, and data-driven improvement recommendations.
"""

import io
from datetime import datetime, timezone
from typing import Any, List, Optional
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.models.batch import BatchEvaluationRun
from app.models.evaluation import EvaluationSubmission
from app.schemas.judge import OrchestratedEvaluationResult
from app.services import batch_service


COLOR_INK = colors.HexColor("#09090b")
COLOR_MUTED = colors.HexColor("#52525b")
COLOR_BORDER = colors.HexColor("#e4e4e7")
COLOR_SURFACE = colors.HexColor("#fafafa")
COLOR_PASS = colors.HexColor("#15803d")
COLOR_PASS_BG = colors.HexColor("#f0fdf4")
COLOR_WARN = colors.HexColor("#b45309")
COLOR_WARN_BG = colors.HexColor("#fffbeb")
COLOR_FAIL = colors.HexColor("#b91c1c")
COLOR_FAIL_BG = colors.HexColor("#fef2f2")


def _safe_xml(text: Optional[str], max_chars: int = 2500) -> str:
    """Escapes XML special characters for ReportLab Paragraph and bounds length cleanly."""
    if not text:
        return ""
    cleaned = str(text).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rstrip() + " [...truncated]"
    return escape(cleaned).replace("\n", "<br/>")


def _score_color(score: float) -> colors.Color:
    if score >= 7.5:
        return COLOR_PASS
    if score >= 4.5:
        return COLOR_WARN
    return COLOR_FAIL


def _verdict_colors(verdict: Optional[str]) -> tuple[colors.Color, colors.Color]:
    if verdict == "Pass":
        return COLOR_PASS, COLOR_PASS_BG
    if verdict == "Fail":
        return COLOR_FAIL, COLOR_FAIL_BG
    return COLOR_WARN, COLOR_WARN_BG


def _build_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "VerityTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=19,
            leading=23,
            textColor=COLOR_INK,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "VeritySubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            textColor=COLOR_MUTED,
            spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "VerityH2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12.5,
            leading=16,
            textColor=COLOR_INK,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "h3": ParagraphStyle(
            "VerityH3",
            parent=base["Heading3"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=14,
            textColor=COLOR_INK,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "VerityBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            textColor=COLOR_INK,
        ),
        "small": ParagraphStyle(
            "VeritySmall",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=COLOR_MUTED,
        ),
        "table_hdr": ParagraphStyle(
            "VerityTblHdr",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=8,
            leading=10,
            textColor=colors.white,
        ),
        "table_cell": ParagraphStyle(
            "VerityTblCell",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10.5,
            textColor=COLOR_INK,
        ),
        "bullet": ParagraphStyle(
            "VerityBullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=13,
            leftIndent=12,
            textColor=COLOR_INK,
            spaceAfter=3,
        ),
    }


def _draw_dimension_bar_chart(
    avg_rel: float,
    avg_acc: float,
    avg_faith: float,
    avg_comp: float,
    avg_overall: float,
) -> Drawing:
    """Creates a clean horizontal vector bar chart for dimension averages (0-10)."""
    width = 480
    height = 138
    d = Drawing(width, height)

    bars = [
        ("Relevance (25%)", avg_rel),
        ("Accuracy (35%)", avg_acc),
        ("Faithfulness / Grounding (25%)", avg_faith),
        ("Completeness (15%)", avg_comp),
        ("Weighted Overall Score", avg_overall),
    ]

    label_x = 6
    bar_x = 175
    max_bar_w = 245
    row_h = 24

    for idx, (label, val) in enumerate(bars):
        y = height - 26 - idx * row_h
        d.add(String(label_x, y + 4, label, fontName="Helvetica-Bold" if idx == 4 else "Helvetica", fontSize=8.5, fillColor=COLOR_INK))
        # Track background
        d.add(Rect(bar_x, y, max_bar_w, 12, fillColor=colors.HexColor("#f4f4f5"), strokeColor=COLOR_BORDER, strokeWidth=0.5, rx=2, ry=2))
        clamped = max(0.0, min(10.0, val))
        fill_w = (clamped / 10.0) * max_bar_w
        if fill_w > 0:
            d.add(Rect(bar_x, y, fill_w, 12, fillColor=_score_color(clamped), strokeWidth=0, rx=2, ry=2))
        d.add(String(bar_x + max_bar_w + 10, y + 3, f"{clamped:.2f} / 10", fontName="Helvetica-Bold", fontSize=8.5, fillColor=COLOR_INK))

    return d


def _generate_batch_recommendations(
    completed_results: List[tuple[str, OrchestratedEvaluationResult]],
    stats: Any,
) -> List[str]:
    """Synthesizes actionable improvement recommendations from recurring evaluation weaknesses."""
    recs: List[str] = []
    total = max(len(completed_results), 1)

    contradiction_cnt = sum(
        1 for _, r in completed_results
        if (r.accuracy and r.accuracy.contradictory_claims)
        or (r.hallucination and r.hallucination.contradicted_claims_count > 0)
    )
    unsupported_cnt = sum(
        1 for _, r in completed_results
        if r.hallucination and r.hallucination.unsupported_claims_count > 0
    )
    omission_cnt = sum(
        1 for _, r in completed_results
        if r.completeness and (len(r.completeness.missing_aspects) > 0 or r.completeness.score < 6.5)
    )
    off_topic_cnt = sum(
        1 for _, r in completed_results
        if r.relevance and r.relevance.score < 6.5
    )

    if contradiction_cnt > 0:
        recs.append(
            f"Eliminate Factual Contradictions ({contradiction_cnt}/{total} records): "
            "Enforce stricter retrieval grounding and entity-date verification prompts before generating final claims."
        )
    if unsupported_cnt > 0:
        recs.append(
            f"Reduce Unsupported Claims ({unsupported_cnt}/{total} records, {stats.hallucination_frequency_pct:.1f}% hallucination rate): "
            "Instruct the AI system to abstain or cite retrieved passages rather than extrapolating unverified details."
        )
    if omission_cnt > 0:
        recs.append(
            f"Improve Multi-Part Completeness ({omission_cnt}/{total} records): "
            "Add checklist-style prompt decomposition so compound questions address every requested sub-part and constraint."
        )
    if off_topic_cnt > 0:
        recs.append(
            f"Tighten Prompt Relevance ({off_topic_cnt}/{total} records): "
            "Align system instructions to directly answer the user's primary question before adding secondary commentary."
        )
    if not recs:
        recs.append(
            "Quality Benchmark Met: All evaluated responses demonstrated high relevance, factual grounding, zero hallucinations, and strong completeness. Continue regression monitoring across future batches."
        )
    return recs


def _build_response_detail_flowables(
    record_label: str,
    question: str,
    ai_response: str,
    reference_answer: Optional[str],
    result: OrchestratedEvaluationResult,
    styles: dict,
) -> List[Any]:
    """Builds ReportLab flowables detailing a single evaluated response."""
    flow: List[Any] = []
    verdict_lbl = (
        result.verdict_details.verdict.value
        if result.verdict_details
        else ("Fail" if (result.overall_score or 0) < 4.5 else ("Pass" if (result.overall_score or 0) >= 7.5 else "Needs Improvement"))
    )
    fg, bg = _verdict_colors(verdict_lbl)

    cap_note = ""
    if (
        result.verdict_details
        and result.verdict_details.score_capped
        and result.verdict_details.raw_weighted_score is not None
    ):
        cap_note = f" (Capped from {result.verdict_details.raw_weighted_score:.2f} raw weighted)"

    score_str = f"{result.overall_score:.2f} / 10.0{cap_note}" if result.overall_score is not None else "N/A"

    banner_tbl = Table(
        [[
            Paragraph(f"<b>{_safe_xml(record_label, 120)}</b>", styles["body"]),
            Paragraph(f"<b>Score:</b> {_safe_xml(score_str)}", styles["body"]),
            Paragraph(f"<b>Verdict: {_safe_xml(verdict_lbl.upper())}</b>", ParagraphStyle("VBadge", parent=styles["body"], textColor=fg, alignment=2)),
        ]],
        colWidths=[165, 195, 130],
    )
    banner_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), bg),
            ("BOX", (0, 0), (-1, -1), 0.75, fg),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    flow.append(banner_tbl)
    flow.append(Spacer(1, 5))

    # Question / AI Response / Reference
    flow.append(Paragraph(f"<b>Question:</b> {_safe_xml(question, 1000)}", styles["body"]))
    flow.append(Spacer(1, 3))
    flow.append(Paragraph(f"<b>AI Response:</b> {_safe_xml(ai_response, 2000)}", styles["body"]))
    if reference_answer:
        flow.append(Spacer(1, 3))
        flow.append(Paragraph(f"<b>Reference Answer:</b> {_safe_xml(reference_answer, 1000)}", styles["small"]))
    flow.append(Spacer(1, 6))

    # Per-Dimension Score & Reasoning Table
    dim_rows = [
        [
            Paragraph("Dimension", styles["table_hdr"]),
            Paragraph("Score", styles["table_hdr"]),
            Paragraph("Classification / Severity", styles["table_hdr"]),
            Paragraph("Agent Reasoning", styles["table_hdr"]),
        ]
    ]
    if result.relevance:
        dim_rows.append([
            Paragraph("Relevance (25%)", styles["table_cell"]),
            Paragraph(f"<b>{result.relevance.score:.1f}/10</b>", styles["table_cell"]),
            Paragraph(_safe_xml(result.relevance.classification.value.replace("_", " ").title()), styles["table_cell"]),
            Paragraph(_safe_xml(result.relevance.reasoning, 700), styles["table_cell"]),
        ])
    if result.accuracy:
        dim_rows.append([
            Paragraph("Accuracy (35%)", styles["table_cell"]),
            Paragraph(f"<b>{result.accuracy.score:.1f}/10</b>", styles["table_cell"]),
            Paragraph(_safe_xml(result.accuracy.classification.value.replace("_", " ").title()), styles["table_cell"]),
            Paragraph(_safe_xml(result.accuracy.reasoning, 700), styles["table_cell"]),
        ])
    if result.hallucination:
        dim_rows.append([
            Paragraph("Hallucination Risk (25%)", styles["table_cell"]),
            Paragraph(f"<b>{result.hallucination.score:.1f}/10</b>", styles["table_cell"]),
            Paragraph(_safe_xml(f"{result.hallucination.severity.value.title()} Risk"), styles["table_cell"]),
            Paragraph(_safe_xml(result.hallucination.reasoning, 700), styles["table_cell"]),
        ])
    if result.completeness:
        dim_rows.append([
            Paragraph("Completeness (15%)", styles["table_cell"]),
            Paragraph(f"<b>{result.completeness.score:.1f}/10</b>", styles["table_cell"]),
            Paragraph(_safe_xml(result.completeness.classification.value.replace("_", " ").title()), styles["table_cell"]),
            Paragraph(_safe_xml(result.completeness.reasoning, 700), styles["table_cell"]),
        ])

    dim_tbl = Table(dim_rows, colWidths=[85, 52, 95, 258], repeatRows=1)
    dim_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), COLOR_INK),
            ("GRID", (0, 0), (-1, -1), 0.4, COLOR_BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_SURFACE]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    flow.append(dim_tbl)

    # Consolidated Verdict Summary
    if result.verdict_details:
        flow.append(Spacer(1, 5))
        flow.append(Paragraph(f"<b>Consolidated Summary:</b> {_safe_xml(result.verdict_details.reasoning_summary, 900)}", styles["small"]))

    # Flagged Hallucinations (unsupported / contradicted claims)
    if result.hallucination:
        flagged = [c for c in result.hallucination.claims if c.status.value in ("unsupported", "contradicted")]
        if flagged:
            flow.append(Spacer(1, 5))
            flow.append(Paragraph("<b>Flagged Hallucinated / Unsupported Claims:</b>", styles["small"]))
            for c in flagged[:6]:
                excerpt_note = f" | Evidence: \"{_safe_xml(c.evidence_excerpt, 200)}\"" if c.evidence_excerpt else ""
                flow.append(
                    Paragraph(
                        f"• <b>[{_safe_xml(c.status.value.upper())}]</b> \"{_safe_xml(c.claim, 300)}\" — {_safe_xml(c.explanation, 300)}{excerpt_note}",
                        styles["bullet"],
                    )
                )

    # Completeness Missing / Partially Addressed Aspects
    if result.completeness and (result.completeness.missing_aspects or result.completeness.partially_addressed_aspects):
        flow.append(Spacer(1, 4))
        flow.append(Paragraph("<b>Missing or Incomplete Aspects:</b>", styles["small"]))
        for m in result.completeness.missing_aspects[:5]:
            flow.append(Paragraph(f"• <b>[MISSING]</b> {_safe_xml(m, 250)}", styles["bullet"]))
        for p in result.completeness.partially_addressed_aspects[:4]:
            flow.append(Paragraph(f"• <b>[PARTIAL]</b> {_safe_xml(p, 250)}", styles["bullet"]))

    # Supporting / Contradicting Citations
    if result.accuracy and result.accuracy.supporting_evidence:
        flow.append(Spacer(1, 4))
        flow.append(Paragraph("<b>Reference Evidence Citations:</b>", styles["small"]))
        for cit in result.accuracy.supporting_evidence[:3]:
            flow.append(
                Paragraph(
                    f"• <b>[{_safe_xml(cit.relation.upper())} | {_safe_xml(cit.source_id)}]</b> \"{_safe_xml(cit.excerpt, 280)}\"",
                    styles["bullet"],
                )
            )

    # Dynamic Evidence, Freshness & Adversarial Audit Summary
    if result.dynamic_evidence:
        dyn = result.dynamic_evidence
        flow.append(Spacer(1, 4))
        dyn_summary = (
            f"<b>Dynamic Evidence &amp; Freshness Audit:</b> "
            f"Mode={_safe_xml(dyn.temporal_intent)} | Status={_safe_xml(dyn.freshness_status.upper())}"
        )
        if dyn.live_fallback_triggered:
            dyn_summary += f" | Live Fallback={dyn.live_passages_count} passage(s)"
        if dyn.adversarial_check_triggered:
            dyn_summary += f" | Devil's Advocate Conflicts={dyn.counter_conflicts_detected}"
        flow.append(Paragraph(dyn_summary, styles["small"]))
        if dyn.freshness_warning:
            flow.append(Paragraph(f"• {_safe_xml(dyn.freshness_warning, 300)}", styles["bullet"]))
        if dyn.adversarial_summary:
            flow.append(Paragraph(f"• {_safe_xml(dyn.adversarial_summary, 300)}", styles["bullet"]))

    flow.append(Spacer(1, 8))
    flow.append(HRFlowable(width="100%", thickness=0.6, color=COLOR_BORDER))
    flow.append(Spacer(1, 10))
    return flow


def _add_page_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(COLOR_MUTED)
    canvas.drawString(20 * mm, 12 * mm, "Verity — Multi-Agent AI Response Evaluation Platform")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_batch_pdf_report(db: Session, batch_id: int) -> bytes:
    """
    Generates a comprehensive multi-page PDF summary report for a BatchEvaluationRun.
    """
    batch = db.query(BatchEvaluationRun).filter(BatchEvaluationRun.id == batch_id).first()
    if not batch:
        raise ValueError(f"Batch evaluation run #{batch_id} not found.")

    stats = batch_service.compute_batch_stats(batch)
    styles = _build_styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=f"Verity Batch Evaluation Report #{batch.id}",
    )

    story: List[Any] = []
    gen_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # Header
    story.append(Paragraph("VERITY — BATCH EVALUATION REPORT", styles["title"]))
    story.append(
        Paragraph(
            f"Batch ID: #{batch.id} &nbsp;|&nbsp; Source File: {_safe_xml(batch.filename, 120)} &nbsp;|&nbsp; "
            f"Status: {_safe_xml(batch.status.upper())} &nbsp;|&nbsp; Generated: {gen_ts}",
            styles["subtitle"],
        )
    )
    story.append(HRFlowable(width="100%", thickness=1.2, color=COLOR_INK))
    story.append(Spacer(1, 10))

    # Executive Summary Metrics Table
    story.append(Paragraph("1. Executive Batch Summary", styles["h2"]))
    completed_cnt = max(stats.completed_rows, 0)
    pass_pct = round((stats.pass_count / completed_cnt) * 100.0, 1) if completed_cnt else 0.0
    needs_pct = round((stats.needs_improvement_count / completed_cnt) * 100.0, 1) if completed_cnt else 0.0
    fail_pct = round((stats.fail_count / completed_cnt) * 100.0, 1) if completed_cnt else 0.0

    kpi_data = [
        [
            Paragraph("Metric", styles["table_hdr"]),
            Paragraph("Value", styles["table_hdr"]),
            Paragraph("Metric", styles["table_hdr"]),
            Paragraph("Value", styles["table_hdr"]),
        ],
        [
            Paragraph("Total CSV Rows", styles["table_cell"]),
            Paragraph(f"<b>{stats.total_rows}</b> (Valid: {stats.valid_rows}, Invalid: {stats.invalid_rows})", styles["table_cell"]),
            Paragraph("Evaluated Records", styles["table_cell"]),
            Paragraph(f"<b>{stats.completed_rows}</b> (Runtime Failed: {stats.failed_rows})", styles["table_cell"]),
        ],
        [
            Paragraph("Average Overall Score", styles["table_cell"]),
            Paragraph(f"<b>{stats.average_overall_score:.2f} / 10.0</b>" if stats.average_overall_score is not None else "N/A", styles["table_cell"]),
            Paragraph("Hallucination Frequency", styles["table_cell"]),
            Paragraph(f"<b>{stats.hallucination_detected_count}/{stats.completed_rows} ({stats.hallucination_frequency_pct:.1f}%)</b>", styles["table_cell"]),
        ],
        [
            Paragraph("Pass Rate", styles["table_cell"]),
            Paragraph(f"<b>{stats.pass_count} ({pass_pct}%)</b>", styles["table_cell"]),
            Paragraph("Needs Improvement", styles["table_cell"]),
            Paragraph(f"<b>{stats.needs_improvement_count} ({needs_pct}%)</b>", styles["table_cell"]),
        ],
        [
            Paragraph("Fail Rate", styles["table_cell"]),
            Paragraph(f"<b>{stats.fail_count} ({fail_pct}%)</b>", styles["table_cell"]),
            Paragraph("Dimension Averages", styles["table_cell"]),
            Paragraph(
                f"Rel: {stats.average_relevance_score or 0:.1f} | Acc: {stats.average_accuracy_score or 0:.1f} | "
                f"Hal: {stats.average_hallucination_score or 0:.1f} | Cmp: {stats.average_completeness_score or 0:.1f}",
                styles["table_cell"],
            ),
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[110, 135, 110, 135])
    kpi_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), COLOR_INK),
            ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_SURFACE]),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(kpi_tbl)
    story.append(Spacer(1, 10))

    # Vector Dimension Chart
    story.append(Paragraph("2. Per-Dimension Performance Chart (0–10 Scale)", styles["h2"]))
    avg_rel = stats.average_relevance_score or 0.0
    avg_acc = stats.average_accuracy_score or 0.0
    avg_faith = max(0.0, 10.0 - (stats.average_hallucination_score or 0.0))
    avg_comp = stats.average_completeness_score or 0.0
    avg_all = stats.average_overall_score or 0.0
    story.append(_draw_dimension_bar_chart(avg_rel, avg_acc, avg_faith, avg_comp, avg_all))
    story.append(Spacer(1, 8))

    # Parse completed items once
    completed_pairs: List[tuple[Any, OrchestratedEvaluationResult]] = []
    for it in batch.items:
        if it.status == "completed" and it.evaluation_result_json:
            try:
                parsed = OrchestratedEvaluationResult.model_validate_json(it.evaluation_result_json)
                completed_pairs.append((it, parsed))
            except Exception:
                continue

    # Improvement Recommendations
    story.append(Paragraph("3. Key Improvement Recommendations", styles["h2"]))
    recs = _generate_batch_recommendations(
        [(it.record_identifier, res) for it, res in completed_pairs],
        stats,
    )
    for rec in recs:
        story.append(Paragraph(f"• {_safe_xml(rec, 600)}", styles["bullet"]))
    story.append(Spacer(1, 8))

    # Batch Overview Table
    story.append(Paragraph("4. Batch Evaluation Overview Table", styles["h2"]))
    tbl_rows = [
        [
            Paragraph("ID", styles["table_hdr"]),
            Paragraph("Question", styles["table_hdr"]),
            Paragraph("Rel", styles["table_hdr"]),
            Paragraph("Acc", styles["table_hdr"]),
            Paragraph("Hal", styles["table_hdr"]),
            Paragraph("Cmp", styles["table_hdr"]),
            Paragraph("Score", styles["table_hdr"]),
            Paragraph("Verdict", styles["table_hdr"]),
        ]
    ]
    for it in batch.items:
        verdict_txt = it.verdict_label if it.status == "completed" and it.verdict_label else it.status.upper()
        tbl_rows.append([
            Paragraph(_safe_xml(it.record_identifier, 40), styles["table_cell"]),
            Paragraph(_safe_xml(it.question or "(Missing question)", 130), styles["table_cell"]),
            Paragraph(f"{it.relevance_score:.1f}" if it.relevance_score is not None else "—", styles["table_cell"]),
            Paragraph(f"{it.accuracy_score:.1f}" if it.accuracy_score is not None else "—", styles["table_cell"]),
            Paragraph(f"{it.hallucination_score:.1f}" if it.hallucination_score is not None else "—", styles["table_cell"]),
            Paragraph(f"{it.completeness_score:.1f}" if it.completeness_score is not None else "—", styles["table_cell"]),
            Paragraph(f"<b>{it.overall_score:.2f}</b>" if it.overall_score is not None else "—", styles["table_cell"]),
            Paragraph(f"<b>{_safe_xml(verdict_txt, 30)}</b>", styles["table_cell"]),
        ])

    overview_tbl = Table(tbl_rows, colWidths=[45, 195, 32, 32, 32, 32, 42, 80], repeatRows=1)
    overview_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), COLOR_INK),
            ("GRID", (0, 0), (-1, -1), 0.4, COLOR_BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, COLOR_SURFACE]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.append(overview_tbl)

    # Detailed Per-Record Breakdown Section
    if completed_pairs:
        story.append(PageBreak())
        story.append(Paragraph("5. Detailed Per-Response Evaluations & Flagged Issues", styles["h2"]))
        story.append(
            Paragraph(
                "Includes agent reasoning, supporting/contradicting citations, flagged hallucinated claims, and completeness omissions for each evaluated submission.",
                styles["subtitle"],
            )
        )
        for it, res in completed_pairs:
            story.extend(
                _build_response_detail_flowables(
                    record_label=f"Row #{it.row_index} — {it.record_identifier}",
                    question=it.question,
                    ai_response=it.ai_response,
                    reference_answer=it.reference_answer,
                    result=res,
                    styles=styles,
                )
            )

    doc.build(story, onFirstPage=_add_page_footer, onLaterPages=_add_page_footer)
    return buf.getvalue()


def generate_submission_pdf_report(db: Session, submission_id: int) -> bytes:
    """
    Generates a structured PDF report for a single completed EvaluationSubmission.
    """
    sub = db.query(EvaluationSubmission).filter(EvaluationSubmission.id == submission_id).first()
    if not sub:
        raise ValueError(f"Evaluation submission #{submission_id} not found.")
    if not sub.evaluation_result:
        raise ValueError(f"Submission #{submission_id} has not been evaluated yet.")

    result = OrchestratedEvaluationResult.model_validate_json(sub.evaluation_result)
    styles = _build_styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=f"Verity Evaluation Report #{sub.id}",
    )

    story: List[Any] = []
    gen_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story.append(Paragraph("VERITY — SINGLE EVALUATION REPORT", styles["title"]))
    story.append(Paragraph(f"Submission ID: #{sub.id} &nbsp;|&nbsp; Generated: {gen_ts}", styles["subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.2, color=COLOR_INK))
    story.append(Spacer(1, 10))

    story.extend(
        _build_response_detail_flowables(
            record_label=f"Submission #{sub.id}",
            question=sub.question,
            ai_response=sub.ai_response,
            reference_answer=sub.reference_answer,
            result=result,
            styles=styles,
        )
    )

    doc.build(story, onFirstPage=_add_page_footer, onLaterPages=_add_page_footer)
    return buf.getvalue()

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, List, Tuple
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.engine.fault_simulator import run_fault_simulation
from app.engine.simplifier import simplify_circuit
from app.engine.simulator import generate_truth_table
from app.engine.test_generator import generate_test_vectors
from app.engine.timing import analyze_timing
from app.models.circuit import Circuit
from app.models.fault_simulation import FaultSimulation
from app.models.report import ReportRecord
from app.models.verification_run import VerificationRun
from app.schemas.report import PDFReportRequest
from app.schemas.testing import FaultModelType, TestGenStrategy
from app.services.circuit_service import compile_circuit_model


def _styled_table(data: List[List[str]], col_widths: List[float] | None = None) -> Table:
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def generate_circuit_pdf_report(
    db: Session,
    circuit: Circuit,
    user_id: str,
    request: PDFReportRequest,
) -> Tuple[bytes, ReportRecord]:
    """Generate a comprehensive PDF verification report using ReportLab and persist metadata."""
    compiled = compile_circuit_model(circuit)
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=request.title,
        author="The Logic Detective",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "LDTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    subtitle_style = ParagraphStyle(
        "LDSub",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    section_style = ParagraphStyle(
        "LDSection",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "LDBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1E293B"),
    )

    story: List[Any] = []
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    story.append(Paragraph(xml_escape(request.title), title_style))
    story.append(
        Paragraph(
            f"The Logic Detective &mdash; Automated Digital Circuit Verification System | Generated: {generated_at}",
            subtitle_style,
        )
    )

    # 1. Circuit Overview
    story.append(Paragraph("1. Circuit Overview", section_style))
    if circuit.description:
        story.append(Paragraph(xml_escape(circuit.description), body_style))
        story.append(Spacer(1, 6))

    overview_rows = [
        ["Property", "Value"],
        ["Circuit Name", circuit.name],
        ["Circuit ID", circuit.id],
        ["Primary Inputs", ", ".join(compiled.inputs)],
        ["Primary Outputs", ", ".join(compiled.outputs)],
        ["Total Gates", str(len(compiled.gates))],
        ["Logic Depth", str(circuit.logic_depth)],
        ["Est. Critical Path Delay", f"{circuit.estimated_delay_ns:.4f} ns"],
        ["Validation Status", "VALID" if circuit.is_valid else "INVALID"],
    ]
    story.append(_styled_table(overview_rows, col_widths=[2.2 * inch, 4.9 * inch]))
    story.append(Spacer(1, 10))

    metadata_summary: Dict[str, Any] = {
        "gate_count": len(compiled.gates),
        "logic_depth": circuit.logic_depth,
        "estimated_delay_ns": circuit.estimated_delay_ns,
    }

    # 2. Timing & Critical Path Analysis
    if request.include_timing_analysis:
        timing = analyze_timing(compiled)
        story.append(Paragraph("2. Logic Depth & Critical-Path Timing Analysis", section_style))
        gate_dist_str = ", ".join(
            f"{k}: {v}" for k, v in timing["gate_type_distribution"].items()
        )
        story.append(
            Paragraph(
                f"<b>Gate Distribution:</b> {gate_dist_str or 'None'} | "
                f"<b>Max Fan-out:</b> {timing['max_fanout']} | "
                f"<b>Avg Fan-out:</b> {timing['average_fanout']}",
                body_style,
            )
        )
        story.append(Spacer(1, 6))

        cp_rows = [["Node", "Type", "Level", "Fanout", "Node Delay (ns)", "Arrival (ns)"]]
        for node in timing["critical_path"]:
            cp_rows.append(
                [
                    node.node_id,
                    node.node_type,
                    str(node.level),
                    str(node.fanout),
                    f"{node.node_delay_ns:.3f}",
                    f"{node.cumulative_arrival_ns:.3f}",
                ]
            )
        story.append(_styled_table(cp_rows, col_widths=[1.4 * inch, 1.3 * inch, 0.8 * inch, 0.8 * inch, 1.4 * inch, 1.4 * inch]))
        story.append(Spacer(1, 10))

    # 3. Boolean Expressions & Simplification
    if request.include_simplification:
        simp = simplify_circuit(compiled, form="dnf", synthesize_netlist=False)
        story.append(Paragraph("3. Boolean Expressions & SymPy Simplification", section_style))
        story.append(
            Paragraph(
                f"<b>Total Literals:</b> {simp['total_original_literals']} &rarr; "
                f"{simp['total_simplified_literals']} "
                f"({simp['overall_reduction_pct']}% reduction)",
                body_style,
            )
        )
        story.append(Spacer(1, 6))
        simp_rows = [["Output", "Simplified DNF", "Simplified CNF", "Literals (Orig -> Simp)"]]
        for item in simp["outputs"]:
            simp_rows.append(
                [
                    item.output_name,
                    item.simplified_dnf[:80],
                    item.simplified_cnf[:80],
                    f"{item.original_literal_count} -> {item.simplified_literal_count}",
                ]
            )
        story.append(_styled_table(simp_rows, col_widths=[1.0 * inch, 2.3 * inch, 2.3 * inch, 1.5 * inch]))
        story.append(Spacer(1, 10))
        metadata_summary["literal_reduction_pct"] = simp["overall_reduction_pct"]

    # 4. Truth Table
    if request.include_truth_table and len(compiled.inputs) <= 10:
        tt_rows = generate_truth_table(compiled)
        shown_rows = tt_rows[: request.max_truth_table_rows]
        story.append(
            Paragraph(
                f"4. Truth Table ({len(shown_rows)} of {len(tt_rows)} rows)",
                section_style,
            )
        )
        header = list(compiled.inputs) + list(compiled.outputs)
        table_data = [header]
        for r in shown_rows:
            row_vals = [str(r.inputs[i]) for i in compiled.inputs] + [
                str(r.outputs[o]) for o in compiled.outputs
            ]
            table_data.append(row_vals)
        col_w = min(0.75 * inch, (7.1 * inch) / max(1, len(header)))
        story.append(_styled_table(table_data, col_widths=[col_w] * len(header)))
        story.append(Spacer(1, 10))

    # 5. Fault Simulation & ATPG Coverage
    if request.include_fault_analysis:
        story.append(Paragraph("5. Fault Simulation & ATPG Coverage Summary", section_style))
        latest_fs = (
            db.query(FaultSimulation)
            .filter(FaultSimulation.circuit_id == circuit.id)
            .order_by(FaultSimulation.created_at.desc())
            .first()
        )
        if latest_fs is not None:
            cov_pct = latest_fs.fault_coverage_pct
            total_f = latest_fs.total_faults
            det_f = latest_fs.detected_faults
            undet_f = latest_fs.undetected_faults
            vec_count = len(latest_fs.test_vectors_used)
            breakdown = latest_fs.fault_details.get("breakdown_by_type", [])
        else:
            atpg = generate_test_vectors(
                compiled,
                strategy=TestGenStrategy.ATPG,
                fault_models=[FaultModelType.SA0, FaultModelType.SA1],
                reduce_vectors=True,
            )
            fs_res = run_fault_simulation(
                compiled,
                vectors=atpg["vectors"],
                fault_models=[
                    FaultModelType.SA0,
                    FaultModelType.SA1,
                    FaultModelType.GATE_MUTATION,
                ],
            )
            cov_pct = fs_res["fault_coverage_pct"]
            total_f = fs_res["total_faults"]
            det_f = fs_res["detected_faults"]
            undet_f = fs_res["undetected_faults"]
            vec_count = len(atpg["vectors"])
            breakdown = [b.model_dump() for b in fs_res["breakdown_by_type"]]

        metadata_summary["fault_coverage_pct"] = cov_pct
        story.append(
            Paragraph(
                f"<b>Fault Coverage:</b> {cov_pct}% ({det_f}/{total_f} detected, "
                f"{undet_f} undetected) using {vec_count} test vector(s).",
                body_style,
            )
        )
        story.append(Spacer(1, 6))
        if breakdown:
            bd_rows = [["Fault Model", "Total", "Detected", "Coverage (%)"]]
            for b in breakdown:
                bd_rows.append(
                    [
                        str(b["fault_type"]),
                        str(b["total"]),
                        str(b["detected"]),
                        f"{b['coverage_pct']}%",
                    ]
                )
            story.append(_styled_table(bd_rows, col_widths=[2.4 * inch, 1.5 * inch, 1.5 * inch, 1.7 * inch]))
            story.append(Spacer(1, 10))

    # 6. Recent Verification History
    recent_runs = (
        db.query(VerificationRun)
        .filter(VerificationRun.circuit_id == circuit.id)
        .order_by(VerificationRun.created_at.desc())
        .limit(8)
        .all()
    )
    if recent_runs:
        story.append(Paragraph("6. Recent Verification Runs", section_style))
        run_rows = [["Run Type", "Verdict", "Summary", "Time (ms)"]]
        for r in recent_runs:
            verdict = "PASS" if r.passed is True else ("FAIL" if r.passed is False else "INFO")
            run_rows.append(
                [r.run_type, verdict, r.summary[:75], f"{r.execution_time_ms:.2f}"]
            )
        story.append(_styled_table(run_rows, col_widths=[1.3 * inch, 0.8 * inch, 4.1 * inch, 0.9 * inch]))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()

    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in circuit.name)
    file_name = f"{safe_name or 'circuit'}_verification_report.pdf"

    record = ReportRecord(
        circuit_id=circuit.id,
        user_id=user_id,
        title=request.title,
        report_type="full_verification",
        file_name=file_name,
        byte_size=len(pdf_bytes),
        metadata_json=metadata_summary,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return pdf_bytes, record

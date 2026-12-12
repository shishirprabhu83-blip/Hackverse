from __future__ import annotations

import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.eee import EEECircuitDefinition, EEESimulationResponse


def generate_eee_pdf_bytes(
    *,
    title: str,
    circuit_name: str,
    circuit: EEECircuitDefinition,
    sim: EEESimulationResponse,
) -> bytes:
    """Build a structured ReportLab engineering report from verified EEE simulation data."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=title)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(title, styles["Title"]))
    story.append(
        Paragraph(
            f"<b>Circuit:</b> {circuit_name} &nbsp;|&nbsp; <b>Domain:</b> {circuit.domain_mode} "
            f"&nbsp;|&nbsp; <b>Generated:</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 10))
    story.append(Paragraph(f"<i>Safety Notice: {sim.safety_disclaimer}</i>", styles["BodyText"]))
    story.append(Spacer(1, 12))

    # 1. Auto-Topology Analysis
    if sim.auto_topology:
        story.append(Paragraph("Automatic Circuit Recognition & Equations", styles["Heading2"]))
        for topo in sim.auto_topology:
            story.append(Paragraph(f"<b>{topo.detected_type}:</b> {topo.summary}", styles["Normal"]))
            for eq in topo.equations:
                story.append(Paragraph(f"&nbsp;&nbsp;• {eq}", styles["Code"]))
        story.append(Spacer(1, 10))

    # 2. DC Operating Point Telemetry Table
    if sim.dc_op and sim.dc_op.components:
        story.append(Paragraph("DC Operating Point & Branch Telemetry", styles["Heading2"]))
        rows = [["Component", "Type", "Drop (V)", "Current (A)", "Power (W)", "State"]]
        for c in sim.dc_op.components:
            rows.append(
                [
                    c.label,
                    c.type,
                    f"{c.voltage_drop_v:.4f}",
                    f"{c.current_a:.5f}",
                    f"{c.power_w:.5f}",
                    c.operating_region + (" [OVERLOAD]" if c.overloaded else ""),
                ]
            )
        tbl = Table(rows, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ]
            )
        )
        story.append(tbl)
        story.append(Spacer(1, 10))

    # 3. AC / Power / Machine Metrics Summary
    if sim.ac_sweep:
        story.append(Paragraph("AC Frequency Response Summary", styles["Heading2"]))
        story.append(
            Paragraph(
                f"Input: {sim.ac_sweep.input_node} -> Output: {sim.ac_sweep.output_node} | "
                f"Max Gain: {sim.ac_sweep.max_gain_db:.2f} dB | "
                f"-3 dB Cutoff: {sim.ac_sweep.cutoff_3db_hz or 'N/A'} Hz | "
                f"Resonance: {sim.ac_sweep.resonance_hz or 'N/A'} Hz",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 8))

    if sim.advanced_analysis:
        story.append(Paragraph("Harmonic Distortion, Noise & Efficiency", styles["Heading2"]))
        adv = sim.advanced_analysis
        story.append(
            Paragraph(
                f"THD: {adv.thd_pct if adv.thd_pct is not None else 'N/A'}% | "
                f"Thermal Noise Est: {adv.estimated_thermal_noise_uv_rms or 'N/A'} µV RMS | "
                f"Efficiency Est: {adv.efficiency_pct if adv.efficiency_pct is not None else 'N/A'}%",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 8))

    # 4. Validation & Diagnostics
    if sim.validation.issues:
        story.append(Paragraph("Validation & Safety Diagnostics", styles["Heading2"]))
        for iss in sim.validation.issues:
            story.append(
                Paragraph(
                    f"[{iss.severity.upper()} - {iss.code}] {iss.message} <i>({iss.suggestion})</i>",
                    styles["Normal"],
                )
            )
        story.append(Spacer(1, 8))

    # 5. Exported SPICE Deck
    story.append(Paragraph("Generated SPICE-Compatible Netlist", styles["Heading2"]))
    for line in sim.spice_netlist.splitlines()[:45]:
        story.append(Paragraph(line.replace("<", "&lt;").replace(">", "&gt;"), styles["Code"]))

    doc.build(story)
    return buf.getvalue()

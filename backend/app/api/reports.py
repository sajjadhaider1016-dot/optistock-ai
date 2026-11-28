"""PDF research summary generated from a stored experiment JSON (never from
hard-coded numbers)."""

from __future__ import annotations

import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from .deps import get_current_user
from .experiments import list_experiments, load_experiment

router = APIRouter(prefix="/reports", tags=["reports"])


def _fmt(v, nd=2):
    if v is None:
        return "–"
    if isinstance(v, float):
        if abs(v) < 1 and v != 0:
            return f"{v:.3f}"
        return f"{v:,.{nd}f}"
    return str(v)


def _chart_policy_costs(exp: dict) -> bytes | None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = (exp.get("policies") or {}).get("summary") or []
    if not rows:
        return None
    labels = [r["policy"] for r in rows]
    fig, ax = plt.subplots(figsize=(6.4, 2.8), dpi=150)
    bottom = [0.0] * len(rows)
    for key, color in (("ordering_cost", "#334155"), ("holding_cost", "#2563eb"),
                       ("shortage_cost", "#d97706")):
        vals = [r.get(key, 0) for r in rows]
        ax.bar(labels, vals, bottom=bottom, color=color, label=key.replace("_", " "))
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_ylabel("Total cost over test period")
    ax.legend(frameon=False, fontsize=7)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def _chart_service_cost(exp: dict) -> bytes | None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = (exp.get("sensitivity") or {}).get("service_level") or []
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(6.4, 2.8), dpi=150)
    for pol in sorted({r["policy"] for r in rows}):
        pts = sorted([r for r in rows if r["policy"] == pol], key=lambda r: r["fill_rate"])
        ax.plot([p["fill_rate"] for p in pts], [p["total_cost"] for p in pts], marker="o", label=pol)
    ax.set_xlabel("Achieved fill rate")
    ax.set_ylabel("Total cost")
    ax.legend(frameon=False, fontsize=7)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()


def build_pdf(exp: dict, exp_id: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    body = styles["BodyText"]
    body.fontSize = 9
    h2 = styles["Heading2"]
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm,
                            title=f"OptiStock AI research summary – {exp_id}")
    meta = exp.get("meta", {})
    story = [Paragraph("OptiStock AI — Research Summary", styles["Title"]),
             Paragraph(f"Experiment <b>{exp_id}</b> · generated from stored results · "
                       f"run {meta.get('timestamp', '?')}", body), Spacer(1, 8)]

    def table(rows: list[list], widths=None):
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 7.5),
                               ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                               ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1"))]))
        return t

    story += [Paragraph("1. Dataset and evaluation design", h2)]
    for k in ("dataset", "dataset_version", "data_split", "n_products", "seed", "cost_assumptions",
              "simulation_assumptions"):
        if k in meta:
            story.append(Paragraph(f"<b>{k.replace('_', ' ').title()}:</b> {meta[k]}", body))
    fc = (exp.get("forecasting") or {})
    if fc.get("summary"):
        story += [Paragraph("2. Forecasting benchmark (rolling-origin)", h2),
                  Paragraph(fc.get("design", ""), body), Spacer(1, 4)]
        rows = [["Model", "MAE", "RMSE", "WAPE", "Bias", "MASE (median)", "Best on"]]
        for r in fc["summary"]:
            rows.append([r["label"], _fmt(r.get("mae")), _fmt(r.get("rmse")), _fmt(r.get("wape")),
                         _fmt(r.get("bias")), _fmt(r.get("mase_median")), r.get("wins", 0)])
        story.append(table(rows))
    pol = exp.get("policies") or {}
    if pol.get("summary"):
        story += [Paragraph("3. Inventory policy comparison (historical simulation)", h2),
                  Paragraph(pol.get("design", ""), body), Spacer(1, 4)]
        rows = [["Policy", "Total cost", "Ordering", "Holding", "Shortage", "Fill rate", "CSL",
                 "Stockout days", "Avg inv."]]
        for r in pol["summary"]:
            rows.append([r["policy"], _fmt(r["total_cost"]), _fmt(r["ordering_cost"]),
                         _fmt(r["holding_cost"]), _fmt(r["shortage_cost"]), _fmt(r["fill_rate"]),
                         _fmt(r["cycle_service_level"]), _fmt(r["stockout_days"], 1),
                         _fmt(r["average_inventory"], 1)])
        story.append(table(rows))
        img = _chart_policy_costs(exp)
        if img:
            story += [Spacer(1, 6), Image(io.BytesIO(img), width=16 * cm, height=7 * cm)]
        if pol.get("paired_tests"):
            story.append(Paragraph("<b>Paired tests:</b> " + "; ".join(
                f"{t['comparison']}: median Δcost {_fmt(t.get('median_diff'))}, "
                f"wins {t.get('wins')}/{t.get('n')}, Wilcoxon p = {_fmt(t.get('p_value'), 4)}"
                for t in pol["paired_tests"]), body))
    rob = exp.get("robustness") or []
    if rob:
        story += [Paragraph("4. Robustness (synthetic scenarios)", h2)]
        rows = [["Scenario", "Policy", "Total cost", "Fill rate", "CSL", "Stockout days"]]
        for r in rob:
            rows.append([r["scenario"], r["policy"], _fmt(r["total_cost"]), _fmt(r["fill_rate"]),
                         _fmt(r["cycle_service_level"]), _fmt(r["stockout_days"], 1)])
        story.append(table(rows))
    img = _chart_service_cost(exp)
    if img:
        story += [Paragraph("5. Sensitivity: service level vs cost", h2),
                  Image(io.BytesIO(img), width=16 * cm, height=7 * cm)]
    if exp.get("findings"):
        story += [Paragraph("6. Findings (computed from the tables above)", h2)]
        story += [Paragraph("• " + f, body) for f in exp["findings"]]
    story += [Paragraph("7. Limitations", h2)]
    for lim in exp.get("limitations", []):
        story.append(Paragraph("• " + lim, body))
    story += [Paragraph("8. Reproducibility", h2),
              Paragraph(f"Command: <font face='Courier'>{meta.get('command', 'python scripts/run_benchmark.py')}</font>. "
                        f"Seed {meta.get('seed')}; dataset version {meta.get('dataset_version')}; "
                        f"software: {meta.get('software', '')}.", body)]
    doc.build(story)
    return buf.getvalue()


@router.get("/research-summary.pdf")
async def research_summary(experiment: str | None = None, _: object = Depends(get_current_user)):
    exp_id = experiment
    if not exp_id:
        items = [e for e in list_experiments() if e.get("kind") == "benchmark"]
        if not items:
            raise HTTPException(404, "No benchmark experiment found. Run scripts/run_benchmark.py.")
        exp_id = items[0]["id"]
    exp = load_experiment(exp_id)
    pdf = await run_in_threadpool(build_pdf, exp, exp_id)
    return StreamingResponse(iter([pdf]), media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="optistock_{exp_id}.pdf"'})

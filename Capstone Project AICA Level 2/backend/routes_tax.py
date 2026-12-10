"""Tax calculation, FY configuration, and stateless CSV export endpoints (/api/tax/*)."""

import csv
import io
from typing import Any

from pydantic import ValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from backend.schemas import ComputeRequest
from backend.seed import SAMPLE_FAMILY
from backend.tax_engine import FINANCIAL_YEARS, calculate_family_summary, serialize_financial_years


def build_comparison_csv(title: str, fy: str, summary: dict[str, Any]) -> str:
    """Render a full family tax comparison matrix as CSV."""
    ay = FINANCIAL_YEARS.get(fy, FINANCIAL_YEARS["2026-27"])["ay"]
    members = summary["memberResults"]

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([f"Bharat TaxPlanner - {title} (FY {fy} / AY {ay})"])
    writer.writerow(["Developed by CA Vineeta Mantri"])
    writer.writerow([])
    writer.writerow(["Component / Head", *[m["name"] for m in members], "Total Family"])

    def write_row(label: str, getter: Any, include_total: bool = True) -> None:
        vals = [getter(m) for m in members]
        if include_total:
            total = sum(v for v in vals if isinstance(v, (int, float)))
            writer.writerow([label, *[round(v) if isinstance(v, float) else v for v in vals], round(total)])
        else:
            writer.writerow([label, *vals, "-"])

    write_row("Gross Salary", lambda m: m["breakdown"]["salary"]["gross"])
    write_row("House Property (Old Net)", lambda m: m["breakdown"]["houseProperty"]["oldNetHP"])
    write_row("Business / Presumptive Profit", lambda m: m["breakdown"]["business"]["profit"])
    write_row(
        "Business Mode",
        lambda m: "-" if m["breakdown"]["business"]["type"] == "none" else f"{m['breakdown']['business']['type'].upper()} ({m['breakdown']['business']['declaredPercentage']}%)",
        include_total=False,
    )
    write_row("Capital Gains (Total)", lambda m: m["breakdown"]["capitalGains"]["total"])
    write_row("Other Sources (Net)", lambda m: m["breakdown"]["otherSources"]["oldNet"])
    write_row("Gross Total Income (Old GTI)", lambda m: m["oldGrossTotalIncome"])
    write_row("Gross Total Income (New GTI)", lambda m: m["newGrossTotalIncome"])
    write_row("Total Old Regime Deductions", lambda m: m["totalOldDeductions"])
    write_row("Taxable Income (Old Regime)", lambda m: m["oldRegime"]["taxableIncome"])
    write_row("Taxable Income (New Regime)", lambda m: m["newRegime"]["taxableIncome"])
    write_row("Tax - Old Regime (with Cess)", lambda m: m["oldRegime"]["totalTax"])
    write_row("Tax - New Regime (with Cess)", lambda m: m["newRegime"]["totalTax"])
    write_row("Recommended Regime", lambda m: m["recommendedRegime"].upper(), include_total=False)
    write_row("Payable Tax (Selected/Optimal)", lambda m: m["finalPayableTax"])

    writer.writerow([])
    writer.writerow(["Optimal Family Tax", summary["totalFamilyTaxOptimal"]])
    writer.writerow(["All New Regime Tax", summary["totalFamilyTaxAllNew"]])
    writer.writerow(["All Old Regime Tax", summary["totalFamilyTaxAllOld"]])
    writer.writerow(["Potential Tax Savings", summary["potentialSavings"]])
    return buf.getvalue()


async def years_handler(_request: Request) -> JSONResponse:
    return JSONResponse({"financialYears": serialize_financial_years(), "sampleFamily": SAMPLE_FAMILY})


async def calculate_handler(request: Request) -> JSONResponse:
    try:
        payload = ComputeRequest.model_validate(await request.json())
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    assessees = [a.model_dump() for a in payload.assessees]
    summary = calculate_family_summary(assessees, payload.fy)
    return JSONResponse({"fy": payload.fy, "summary": summary})


async def export_stateless_csv_handler(request: Request) -> Response:
    try:
        body = await request.json()
        payload = ComputeRequest.model_validate(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors())

    title = str(body.get("title") or "Family Tax Plan")
    assessees = [a.model_dump() for a in payload.assessees]
    summary = calculate_family_summary(assessees, payload.fy)
    csv_text = build_comparison_csv(title, payload.fy, summary)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="bharat-taxplanner-report.csv"'},
    )


tax_routes = [
    Route("/api/tax/years", years_handler, methods=["GET"]),
    Route("/api/tax/calculate", calculate_handler, methods=["POST"]),
    Route("/api/tax/export/csv", export_stateless_csv_handler, methods=["POST"]),
]

"""Pydantic v2 request and response validation schemas."""

from typing import Any, Literal
from pydantic import BaseModel, Field


class SalaryInput(BaseModel):
    gross: float = 0
    hraExempt: float = 0
    ltaExempt: float = 0
    profTax: float = 0


class HousePropertyInput(BaseModel):
    selfLoanInterest: float = 0
    letOutRent: float = 0
    municipalTaxes: float = 0
    letOutLoanInterest: float = 0


class BusinessInput(BaseModel):
    type: Literal["none", "regular", "44ad", "44ada", "44ae"] = "none"
    grossReceipts: float = 0
    declaredPercentage: float = 8
    expenses: float = 0
    heavyVehicles: float = 0
    otherVehicles: float = 0


class CapitalGainsInput(BaseModel):
    stcg111A: float = 0
    stcgNormal: float = 0
    ltcg112A: float = 0
    ltcgNormal: float = 0


class OtherSourcesInput(BaseModel):
    savingsInterest: float = 0
    depositInterest: float = 0
    dividendIncome: float = 0
    familyPension: float = 0
    otherIncome: float = 0


class DeductionsInput(BaseModel):
    sec80C: float = 0
    sec80CCD1B: float = 0
    sec80CCD2: float = 0
    sec80DSelf: float = 0
    sec80DParents: float = 0
    parentsAreSenior: bool = True
    sec80E: float = 0
    sec80G: float = 0
    sec80Other: float = 0


class AssesseePayload(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    type: Literal["individual", "huf"] = "individual"
    age: int = Field(default=30, ge=1, le=120)
    selectedRegime: Literal["auto", "new", "old"] = "auto"
    salary: SalaryInput = Field(default_factory=SalaryInput)
    houseProperty: HousePropertyInput = Field(default_factory=HousePropertyInput)
    business: BusinessInput = Field(default_factory=BusinessInput)
    capitalGains: CapitalGainsInput = Field(default_factory=CapitalGainsInput)
    otherSources: OtherSourcesInput = Field(default_factory=OtherSourcesInput)
    deductions: DeductionsInput = Field(default_factory=DeductionsInput)


class ComputeRequest(BaseModel):
    fy: str = "2026-27"
    assessees: list[AssesseePayload] = Field(default_factory=list)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    fullName: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["ca", "family"] = "family"
    guestAssessees: list[AssesseePayload] | None = None
    guestFy: str | None = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class PlanCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    clientCode: str = Field(default="", max_length=40)
    fy: str = "2026-27"
    notes: str = Field(default="", max_length=2000)
    template: Literal["sample", "blank", "custom"] = "sample"
    assessees: list[AssesseePayload] | None = None


class PlanUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    clientCode: str | None = Field(default=None, max_length=40)
    fy: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    assessees: list[AssesseePayload] | None = None


class SnapshotCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=160)


class PlanImportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    clientCode: str = Field(default="", max_length=40)
    fy: str = "2026-27"
    notes: str = Field(default="", max_length=2000)
    assessees: list[dict[str, Any]] = Field(min_length=1)

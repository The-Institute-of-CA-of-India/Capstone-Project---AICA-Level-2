"""Validated record types. Field names match the front end and backup files."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

TYPES = ("Individual", "HUF", "Partnership firm", "LLP", "Private Ltd company",
         "Public Ltd company", "Trust / Society")
SERVICES = ("Income Tax", "GST", "TDS", "Audit", "ROC", "Accounting", "Payroll")
STATUSES = ("To do", "Awaiting docs", "In progress", "Under review", "Done")
ROLES = ("Partner", "Manager", "Senior", "Article assistant", "Accountant", "Admin")
ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _blank(value):
    return "" if value is None else value


def _check_date(value: str) -> str:
    if value:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("date must be YYYY-MM-DD")
        date.fromisoformat(value)
    return value


def _required_date(value: str) -> str:
    if not value:
        raise ValueError("date is required")
    return _check_date(value)


def _number(value):
    return 0 if value in (None, "") else value


Text = Annotated[str, BeforeValidator(_blank), Field(max_length=200)]
LongText = Annotated[str, BeforeValidator(_blank), Field(max_length=5000)]
Required = Annotated[str, Field(min_length=1, max_length=200)]
OptDate = Annotated[str, BeforeValidator(_blank), AfterValidator(_check_date)]
ReqDate = Annotated[str, BeforeValidator(_blank), AfterValidator(_required_date)]
Money = Annotated[float, BeforeValidator(_number), Field(ge=0, le=1e12, allow_inf_nan=False)]
Ref = Annotated[str, BeforeValidator(_blank), Field(max_length=64, pattern=r"^[A-Za-z0-9_-]*$")]
Upper = Annotated[Text, AfterValidator(str.upper)]


class Record(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class Client(Record):
    name: Required
    type: Literal[TYPES] = "Individual"
    staff: Ref = ""
    pan: Upper = ""
    gstin: Upper = ""
    phone: Text = ""
    email: Text = ""
    services: list[Literal[SERVICES]] = Field(default_factory=list, max_length=len(SERVICES))
    fee: Money = 0
    since: OptDate = ""
    address: LongText = ""
    notes: LongText = ""
    sample: bool = False


class Task(Record):
    title: Required
    client: Ref = ""
    period: Text = ""
    due: ReqDate
    staff: Ref = ""
    status: Literal[STATUSES] = "To do"
    priority: Literal["Normal", "High"] = "Normal"
    ack: Text = ""
    doneOn: OptDate = ""
    notes: LongText = ""
    sample: bool = False


class Invoice(Record):
    no: Required
    date: ReqDate
    client: Ref = ""
    desc: Annotated[str, Field(min_length=1, max_length=5000)]
    sac: Text = ""
    fee: Money = 0
    gst: Annotated[Literal["18", "0"], BeforeValidator(lambda v: str(v))] = "18"
    supply: Literal["intra", "inter"] = "intra"
    ope: Money = 0
    received: Money = 0
    recvDate: OptDate = ""
    mode: Text = ""
    sample: bool = False


class Staff(Record):
    name: Required
    role: Literal[ROLES] = "Senior"
    phone: Text = ""
    email: Text = ""
    sample: bool = False


class Firm(Record):
    name: Text = ""
    frn: Text = ""
    gstin: Upper = ""
    pan: Upper = ""
    phone: Text = ""
    email: Text = ""
    prefix: Text = ""
    address: LongText = ""
    bank: LongText = ""


COLLECTIONS: dict[str, type[Record]] = {
    "clients": Client, "tasks": Task, "invoices": Invoice, "staff": Staff,
}

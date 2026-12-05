"""Structured-output schemas for Claude. Every extracted item carries its source.

All fields are required in the JSON schema; "not in the document" is expressed
as null (single items) or an empty list, never by leaving a field out.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

SOURCE_CLAUSE = (
    "Verbatim passage copied character for character from the document text that states this item: "
    "one contiguous passage, usually one or two sentences. Never paraphrase or combine passages."
)
PAGE = "1-based page number from the '=== PAGE n ===' marker of the page where source_clause starts."
CLAUSE_REF = "Clause number exactly as printed (for example '4.4' or '1.8'), or null if the passage has none."
AMOUNT = (
    "Whole rupees as an integer, only if the document states an INR amount (1 crore = 10000000, "
    "1 lakh = 100000). Null for percentages, formulas, other currencies or anything not stated."
)


class Sourced(BaseModel):
    source_clause: str = Field(description=SOURCE_CLAUSE)
    page: int = Field(description=PAGE)
    clause_ref: Optional[str] = Field(description=CLAUSE_REF)


class TextItem(Sourced):
    value: str = Field(description="The value as stated in the document.")


class SumInsured(Sourced):
    amount_inr: Optional[int] = Field(description="Total sum insured. " + AMOUNT)
    text: str = Field(description="The total sum insured as written.")
    basis: Optional[str] = Field(description="Basis of valuation as stated (for example reinstatement value), or null.")


class Period(Sourced):
    start_date: Optional[str] = Field(description="Start date as YYYY-MM-DD, or null if not stated.")
    end_date: Optional[str] = Field(description="End date as YYYY-MM-DD, or null if not stated.")
    text: str = Field(description="The period as written.")


class Deductible(Sourced):
    applies_to: str = Field(description="What the deductible applies to, as stated (for example 'each and every loss, all perils').")
    amount_inr: Optional[int] = Field(description=AMOUNT)
    text: str = Field(description="The deductible as written.")


class SubLimit(Sourced):
    name: str = Field(description="Short name of the cover or peril the sub-limit applies to.")
    amount_inr: Optional[int] = Field(description="The fixed cap. " + AMOUNT)
    limit_text: str = Field(description="The full limit as written, including any percentage, maximum and basis.")


class Term(Sourced):
    title: str = Field(description="Heading of the clause as printed, or a 2-5 word label if it has none.")
    summary: str = Field(description="One plain-English sentence on what the clause does. Neutral, no opinion.")


class NotificationPeriod(Sourced):
    days: Optional[int] = Field(description="Number of days stated for notifying a claim, or null if no number is stated.")
    text: str = Field(description="The notification requirement as written.")


class PolicyExtraction(BaseModel):
    policy_number: Optional[TextItem]
    insured: Optional[TextItem]
    insurer: Optional[TextItem]
    sum_insured: Optional[SumInsured]
    period: Optional[Period]
    deductibles: list[Deductible]
    sub_limits: list[SubLimit]
    exclusions: list[Term]
    warranties: list[Term]
    conditions: list[Term]
    claim_notification_period: Optional[NotificationPeriod]


# -----------------------------------------------------------------------------
# What Claude returns for /analyse-policy: one flat list of clauses.
#
# A nested schema with one object type per field (as in PolicyExtraction above)
# is too large for the API's structured-output grammar, so the model fills a
# single clause type and app/extraction.py groups the list into
# PolicyExtraction's shape.
# -----------------------------------------------------------------------------

Category = Literal[
    "policy_number", "insured", "insurer", "sum_insured", "period", "deductible",
    "sub_limit", "exclusion", "warranty", "condition", "claim_notification_period",
]


class ExtractedClause(BaseModel):
    category: Category = Field(
        description="What this clause states. At most one each of policy_number, insured, insurer, sum_insured, period "
        "and claim_notification_period; one entry per deductible, sub_limit, exclusion, warranty and condition."
    )
    name: str = Field(
        description="Short label. deductible: what it applies to. sub_limit: the cover or peril. exclusion, warranty, "
        "condition: the clause heading as printed. Other categories: the field name."
    )
    text: str = Field(
        description="exclusion, warranty, condition: one neutral plain-English sentence on what the clause does. "
        "All other categories: the value as written in the document."
    )
    detail: Optional[str] = Field(description="sum_insured: basis of valuation as stated. Otherwise null.")
    amount_inr: Optional[int] = Field(description="sum_insured (total), deductible, sub_limit: " + AMOUNT)
    days: Optional[int] = Field(description="claim_notification_period: number of days stated, else null. Otherwise null.")
    start_date: Optional[str] = Field(description="period: start date as YYYY-MM-DD if stated. Otherwise null.")
    end_date: Optional[str] = Field(description="period: end date as YYYY-MM-DD if stated. Otherwise null.")
    source_clause: str = Field(description=SOURCE_CLAUSE)
    page: int = Field(description=PAGE)
    clause_ref: str = Field(description="Clause number exactly as printed (for example '4.4'), or an empty string if none.")


class ClauseList(BaseModel):
    clauses: list[ExtractedClause]


class Change(BaseModel):
    field: str = Field(
        description="Dotted path naming what changed, for example 'deductibles.all_perils', 'sub_limits.earthquake', "
        "'exclusions.fire_and_explosion', 'claim_notification_period', 'sum_insured'."
    )
    old: Optional[str] = Field(description="The term in the OLD policy, briefly as stated; null if the term was added.")
    new: Optional[str] = Field(description="The term in the NEW policy, briefly as stated; null if the term was removed.")
    direction: Literal["broader", "narrower"] = Field(
        description="From the insured's point of view: broader = more or easier cover; narrower = less cover, more cost "
        "borne by the insured, or stricter conditions."
    )
    rating: Literal["High", "Medium", "Low"]
    reason: str = Field(description="One line, under 25 words, explaining the effect on the insured.")
    old_source_clause: Optional[str] = Field(description="Verbatim passage from the OLD document, or null if the term was added.")
    old_page: Optional[int] = Field(description="Page of old_source_clause in the OLD document, or null.")
    new_source_clause: Optional[str] = Field(description="Verbatim passage from the NEW document, or null if the term was removed.")
    new_page: Optional[int] = Field(description="Page of new_source_clause in the NEW document, or null.")


class Comparison(BaseModel):
    changes: list[Change]


# -----------------------------------------------------------------------------
# /extract-incident: facts of a loss from an incident report email.
#
# The email is treated as a one-page document: page is always 1, and
# source_text is a verbatim passage from the subject or body.
# -----------------------------------------------------------------------------

EMAIL_SOURCE = (
    "Verbatim passage copied character for character from the email subject or body that states this item: "
    "one contiguous passage, usually one sentence. Never paraphrase or combine passages."
)


class EmailSourced(BaseModel):
    source_text: str = Field(description=EMAIL_SOURCE)


class IncidentDate(EmailSourced):
    value: Optional[str] = Field(
        description="Date of loss as YYYY-MM-DD. If the email gives a relative date ('yesterday', 'last night'), "
        "resolve it from the email's sent date; if the date cannot be fixed to one day, null."
    )
    as_written: str = Field(description="The date as written in the email.")


class IncidentText(EmailSourced):
    value: str = Field(description="The value, briefly, as stated in the email.")


class IncidentCause(EmailSourced):
    value: str = Field(
        description="Short cause of loss label in the style of a claims register, for example 'Fire', 'Flood', "
        "'Machinery breakdown', 'Theft', 'Collision', 'Cyclone', 'Explosion'. Only a cause the email states."
    )


class IncidentDescription(EmailSourced):
    value: str = Field(description="Two or three neutral, factual sentences on what happened, using only facts in the email.")


class IncidentAmount(EmailSourced):
    value: Optional[int] = Field(
        description="Estimated loss in whole rupees, only if the email states an INR estimate (1 crore = 10000000, "
        "1 lakh = 100000). Null for other currencies, ranges without a figure, or anything not stated."
    )
    as_written: str = Field(description="The estimate as written in the email.")


class IncidentExtraction(BaseModel):
    date_of_loss: Optional[IncidentDate]
    location: Optional[IncidentText]
    cause: Optional[IncidentCause]
    description: Optional[IncidentDescription]
    estimated_loss: Optional[IncidentAmount]
    policy_reference: Optional[IncidentText] = Field(
        description="Policy number exactly as quoted in the email (for example 'IG/PAR/2025-26/0101'), or null if none is quoted."
    )

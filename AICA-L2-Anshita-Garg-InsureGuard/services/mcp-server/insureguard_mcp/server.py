"""InsureGuard MCP server (official MCP Python SDK, stdio transport).

    python -m insureguard_mcp.server

Every tool is read-only: it selects from Supabase and never writes.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Annotated, Any, Callable, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from . import tools
from .config import get_settings
from .store import Store, StoreError, make_store

log = logging.getLogger("insureguard.mcp")

INSTRUCTIONS = """\
InsureGuard holds a corporate insurance programme (synthetic data): policies, premium history, claims and AI analyses of policy wordings.
- Amounts are reported in INR crore (fields ending _cr); 1 crore = 1,00,00,000 rupees.
- Financial years run 1 April to 31 March and are written like FY2024-25.
- "Days left" and claim ages are measured to the as_of date in each answer.
- Draft claims (from incident emails, not yet notified to insurers) are not counted in claim totals.
- All tools are read-only. Say when a value comes from an AI analysis that is not verified.
"""

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)


def build_server(store_factory: Callable[[], Store] | None = None, as_of: Callable[[], date] | None = None) -> MCPServer:
    """The server. Tests pass an in-memory store and a fixed as-at date."""
    settings = get_settings()
    store_factory = store_factory or (lambda: make_store(settings))
    as_of = as_of or settings.as_of

    def run(fn: Callable[..., dict], *args: Any, with_date: bool = True, **kwargs: Any) -> dict:
        try:
            store = store_factory()
            if kwargs:
                return fn(store, as_of(), **kwargs)
            return fn(store, *args, as_of()) if with_date else fn(store, *args)
        except tools.InputError as e:
            raise ToolError(str(e)) from e
        except StoreError as e:
            raise ToolError(str(e)) from e

    server = MCPServer(
        name="insureguard",
        title="InsureGuard",
        description="Read-only access to the InsureGuard insurance programme: policies, renewals, premium, claims and policy wording gaps.",
        instructions=INSTRUCTIONS,
        version="0.1.0",
    )

    @server.tool(annotations=READ_ONLY)
    def get_expiring_policies(
        days: Annotated[int, Field(ge=1, le=tools.MAX_EXPIRY_DAYS, description="Look-ahead window in days from the as-at date, 1 to 730.")],
    ) -> dict[str, Any]:
        """Active policies whose period ends within the next `days` days, soonest first, with days left, RAG status
        (red <=30, amber <=60, yellow <=90, green beyond), lead insurer, broker, latest premium in crore and renewal checklist progress."""
        return run(tools.get_expiring_policies, days)

    @server.tool(annotations=READ_ONLY)
    def get_claim_status(
        claim_no: Annotated[str, Field(min_length=1, max_length=60, description="Claim number, e.g. CLM/2025-26/OFF/006. Case and spaces are ignored.")],
    ) -> dict[str, Any]:
        """Status and figures of one claim: dates, days to intimate (delayed if over 7), cause, surveyor, reserve, paid,
        outstanding and incurred in crore, last payment. For a draft claim: estimated loss and the deadline to notify the insurer.
        Returns found=false with similar claim numbers if the number does not exist."""
        return run(tools.get_claim_status, claim_no)

    @server.tool(annotations=READ_ONLY)
    def premium_trend(
        policy_class: Annotated[str, Field(min_length=1, max_length=60, description="Class name (e.g. 'Marine Cargo') or code (e.g. 'MC').")],
        years: Annotated[int, Field(ge=1, le=tools.MAX_TREND_YEARS, description="Number of most recent financial years, 1 to 10.")],
    ) -> dict[str, Any]:
        """Premium by financial year for one policy class: premium, sum insured, rate on sum insured, deductible,
        year-on-year change and compound annual growth. Returns found=false with the list of classes if the class is unknown."""
        return run(tools.premium_trend, policy_class, years, with_date=False)

    @server.tool(annotations=READ_ONLY)
    def claims_summary(
        from_fy: Annotated[str, Field(min_length=7, max_length=12, description="First financial year of loss, e.g. FY2021-22.")],
        to_fy: Annotated[str, Field(min_length=7, max_length=12, description="Last financial year of loss, e.g. FY2025-26.")],
    ) -> dict[str, Any]:
        """Claims with a date of loss in the FY range: totals (count, open, paid, outstanding, incurred, delayed intimations,
        largest loss), by FY with loss ratio where premium exists, by class and by status. Drafts are reported separately."""
        return run(tools.claims_summary, from_fy, to_fy)

    @server.tool(annotations=READ_ONLY)
    def analyse_policy_gap(
        policy_id: Annotated[str, Field(min_length=1, max_length=60, description="Policy UUID or policy number, e.g. IG/OFF/2025-26/0001.")],
    ) -> dict[str, Any]:
        """Reads the latest AI analysis of a policy's wording (policy_analyses) and lists gaps, most serious first: unverified
        analysis, quotes not found in the wording, sum insured / deductible / period differing from the register, missing or
        short claim notification period. Each finding carries its source clause and page. Also lists sub-limits and exclusions."""
        return run(tools.analyse_policy_gap, policy_id)

    @server.tool(annotations=READ_ONLY)
    def list_claims(
        status: Annotated[Literal["open", "closed", "all"], Field(description="open = intimated, under survey or open.")] = "all",
        delayed_only: Annotated[bool, Field(description="Only claims intimated more than 7 days after the loss.")] = False,
        sort_by: Annotated[Literal["incurred", "date_of_loss", "days_to_intimate"], Field(description="incurred = largest first.")] = "incurred",
        from_fy: Annotated[str | None, Field(min_length=7, max_length=12, description="Optional first FY of loss, e.g. FY2021-22.")] = None,
        to_fy: Annotated[str | None, Field(min_length=7, max_length=12, description="Optional last FY of loss.")] = None,
        policy_class: Annotated[str | None, Field(min_length=1, max_length=60, description="Optional class name or code.")] = None,
        limit: Annotated[int, Field(ge=1, le=tools.MAX_LIST, description="Rows to return, 1 to 25.")] = 10,
    ) -> dict[str, Any]:
        """Individual claims with filters and sorting, e.g. the largest open claims (status=open, sort_by=incurred) or claims
        intimated late (delayed_only=true, sort_by=days_to_intimate). Drafts are excluded. Returns up to `limit` rows plus the
        number matching and their total incurred in crore."""
        return run(tools.list_claims, status=status, delayed_only=delayed_only, sort_by=sort_by, from_fy=from_fy, to_fy=to_fy,
                   policy_class=policy_class, limit=limit)

    @server.tool(annotations=READ_ONLY)
    def compare_premium_rates(
        years: Annotated[int, Field(ge=1, le=tools.MAX_TREND_YEARS, description="How many years back to compare, e.g. 3.")],
    ) -> dict[str, Any]:
        """Every policy class at once: rate on sum insured (premium / sum insured) in the latest FY against `years` years
        earlier, with rate, premium and sum insured change in percent, highest rate increase first. Use premium_trend for
        one class year by year."""
        return run(tools.compare_premium_rates, years, with_date=False)

    return server


def main() -> None:
    logging.basicConfig(level=logging.WARNING)  # stdout is the protocol channel; logs go to stderr
    build_server().run("stdio")


if __name__ == "__main__":
    main()

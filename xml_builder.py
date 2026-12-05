"""
Common helpers for building Tally-compatible XML (ENVELOPE / IMPORTDATA format).
Tally ERP 9 / Tally Prime both accept this XML via:
 Gateway of Tally -> Import Data -> Vouchers / Masters  (or via a .xml file double-import)
"""
from __future__ import annotations
from xml.sax.saxutils import escape as _xml_escape
from datetime import datetime, date
import re


def esc(value) -> str:
    """Escape a value for safe inclusion in XML text nodes AND attribute values.
    Quotes are escaped too, so names like Ram "Ramu" Traders cannot break NAME="..."."""
    if value is None:
        return ""
    return _xml_escape(str(value).strip(), {'"': "&quot;"})


def amt(value) -> str:
    """Format a money/quantity value as a fixed 2-decimal string (no '1e-05', no '-0.00')."""
    return f"{round(float(value), 2) + 0.0:.2f}"


def tag(name: str, value, attrs: str = "") -> str:
    """Build a simple <NAME attrs>value</NAME> element. Empty values are allowed."""
    return f"<{name}{attrs}>{esc(value)}</{name}>"


_ISO_LIKE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[ T]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?$")


def parse_date_to_tally(value) -> str:
    """
    Convert many common date representations into Tally's YYYYMMDD format.
    Accepts datetime/date objects, Excel-read strings such as '2024-04-01 00:00:00',
    and common string formats.
    """
    if value is None or str(value).strip() == "":
        return ""
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y%m%d")
    s = str(value).strip()
    # Already in YYYYMMDD
    if re.fullmatch(r"\d{8}", s):
        return s
    # ISO date, optionally followed by a time (pandas reads Excel date cells this way)
    m = _ISO_LIKE.match(s)
    if m:
        return f"{m.group(1)}{m.group(2)}{m.group(3)}"
    fmts = [
        "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
        "%Y/%m/%d",
        "%d-%b-%Y", "%d-%B-%Y",
        "%m/%d/%Y",
        "%d-%m-%y", "%d/%m/%y",
    ]
    for f in fmts:
        try:
            return datetime.strptime(s, f).strftime("%Y%m%d")
        except ValueError:
            continue
    # Last resort: strip non-digits and hope it's already close to right shape
    digits = re.sub(r"\D", "", s)
    if len(digits) == 8:
        return digits
    return ""


def clean_amount(value) -> float:
    """Parse a numeric amount that may contain currency symbols, commas, spaces."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value)
    s = re.sub(r"[^\d.\-]", "", s)
    if s in ("", "-", "."):
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def envelope(request_desc_report: str, static_vars: dict, messages: list[str],
             request_type: str = "Import Data") -> str:
    """
    Wrap one or more <TALLYMESSAGE>...</TALLYMESSAGE> blocks into the full
    ENVELOPE/HEADER/BODY/IMPORTDATA structure Tally expects for XML import.
    """
    sv = "".join(f"<{k}>{esc(v)}</{k}>" for k, v in static_vars.items() if v not in (None, ""))
    body_messages = "".join(messages)
    xml = f"""<ENVELOPE>
 <HEADER>
  <TALLYREQUEST>{esc(request_type)}</TALLYREQUEST>
 </HEADER>
 <BODY>
  <IMPORTDATA>
   <REQUESTDESC>
    <REPORTNAME>{esc(request_desc_report)}</REPORTNAME>
    <STATICVARIABLES>
     {sv}
    </STATICVARIABLES>
   </REQUESTDESC>
   <REQUESTDATA>
    {body_messages}
   </REQUESTDATA>
  </IMPORTDATA>
 </BODY>
</ENVELOPE>"""
    return xml


def tally_message(inner_xml: str) -> str:
    return f'<TALLYMESSAGE xmlns:UDF="TallyUDF">{inner_xml}</TALLYMESSAGE>'

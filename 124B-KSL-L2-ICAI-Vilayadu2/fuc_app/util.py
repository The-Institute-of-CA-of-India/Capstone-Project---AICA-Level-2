"""Small helpers: money, dates, Indian number formatting, safe arithmetic."""
import ast
import datetime as dt
import operator
import re
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.USub: operator.neg, ast.UAdd: operator.pos}


def safe_eval(expr):
    """Evaluate simple arithmetic such as '414+94' or '11683*5+1' (no names, no calls)."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return Decimal(str(n.value))
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("unsupported expression")
    return ev(ast.parse(expr.strip(), mode="eval"))


def D(x):
    """Anything -> Decimal. Blank / junk -> 0. '(1,234)' -> -1234. '=414+94' -> 508."""
    if x is None or x == "":
        return Decimal(0)
    if isinstance(x, Decimal):
        return x
    if isinstance(x, bool):
        return Decimal(int(x))
    if isinstance(x, int):
        return Decimal(x)
    if isinstance(x, float):
        return Decimal(str(x))
    s = str(x).strip().replace(",", "").replace("\u20b9", "").replace("Rs.", "").replace("INR", "").strip()
    if not s:
        return Decimal(0)
    if s.startswith("="):
        try:
            return safe_eval(s[1:])
        except Exception:
            return Decimal(0)
    neg = s.startswith("(") and s.endswith(")")
    if neg:
        s = s[1:-1]
    try:
        v = Decimal(s)
    except InvalidOperation:
        return Decimal(0)
    return -v if neg else v


def is_number(x):
    if x is None or x == "":
        return False
    try:
        if isinstance(x, str):
            s = x.strip().replace(",", "")
            if s.startswith("="):
                safe_eval(s[1:])
                return True
            Decimal(s.strip("()"))
            return True
        Decimal(str(x))
        return True
    except Exception:
        return False


def r0(x):
    return D(x).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def r2(x):
    return D(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _indian_group(int_part: str) -> str:
    if len(int_part) <= 3:
        return int_part
    head, tail = int_part[:-3], int_part[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def inr(x, dec=0, brackets=True, blank_zero=False):
    """Indian-style grouping. Negatives as (1,23,456) when brackets=True."""
    v = D(x)
    if blank_zero and v == 0:
        return ""
    q = r2(v) if dec else r0(v)
    neg = q < 0
    s = f"{abs(q):.{dec}f}"
    ip, _, fp = s.partition(".")
    out = _indian_group(ip) + (("." + fp) if dec else "")
    if neg:
        return f"({out})" if brackets else f"-{out}"
    return out


def rs(x):
    """'Rs.51,678/-' for letters."""
    return f"Rs.{inr(abs(D(x)), brackets=False)}/-"


# ----- dates ---------------------------------------------------------------
_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y",
            "%d-%b-%Y", "%d-%b-%y", "%d/%m/%y", "%d %b %y", "%d %B %y")


def to_date(x):
    if x is None or x == "":
        return None
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    s = str(x).strip()
    for f in _FORMATS:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def iso(x):
    d = to_date(x)
    return d.isoformat() if d else ""


def fdate(x, blank="__________"):
    d = to_date(x)
    return f"{d.day} {d.strftime('%B %Y')}" if d else blank


def fy_label(d):
    d = to_date(d)
    if not d:
        return ""
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{(y + 1) % 100:02d}"


def next_fy_label(label):
    try:
        y = int(label[:4]) + 1
        return f"{y}-{(y + 1) % 100:02d}"
    except Exception:
        return ""


def months_between(start, end):
    s, e = to_date(start), to_date(end)
    if not s or not e:
        return 0
    return (e.year - s.year) * 12 + (e.month - s.month) + 1


# ----- format validators ---------------------------------------------------
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
CSR1_RE = re.compile(r"^CSR000\d{5}$")
UDIN_RE = re.compile(r"^\d{6}[0-9A-Z]{12}$")
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")

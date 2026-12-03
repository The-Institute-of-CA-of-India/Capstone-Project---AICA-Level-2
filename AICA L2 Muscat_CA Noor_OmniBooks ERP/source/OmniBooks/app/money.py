"""Money helpers. All amounts are integers in baisa (1 OMR = 1000 baisa). Never floats."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def parse(value) -> int:
    """'1.800' / '1,050.000' / 1.8 -> baisa int. Empty -> 0. Raises ValueError on junk."""
    if value is None:
        return 0
    if isinstance(value, int):
        return value * 1000
    s = str(value).strip().replace(",", "").replace("OMR", "").replace("RO", "").strip()
    if s == "":
        return 0
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"Not a valid amount: {value!r}")
    return int((d * 1000).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def fmt(baisa, blank_zero=False) -> str:
    if baisa is None:
        return ""
    baisa = int(baisa)
    if blank_zero and baisa == 0:
        return ""
    sign = "-" if baisa < 0 else ""
    b = abs(baisa)
    return f"{sign}{b // 1000:,}.{b % 1000:03d}"


def to_decimal(baisa) -> Decimal:
    return (Decimal(int(baisa or 0)) / 1000).quantize(Decimal("0.001"))


def div_round(num: int, den: int) -> int:
    """Integer division rounded half away from zero."""
    if den == 0:
        raise ZeroDivisionError
    sign = -1 if (num < 0) ^ (den < 0) else 1
    num, den = abs(num), abs(den)
    return sign * ((2 * num + den) // (2 * den))


def vat_on_net(net: int, rate_bp: int) -> int:
    """VAT on a VAT-exclusive amount. rate_bp: 500 = 5%."""
    return div_round(net * rate_bp, 10000)


def vat_from_gross(gross: int, rate_bp: int) -> int:
    """VAT contained in a VAT-inclusive amount: gross x rate/(1+rate)."""
    return div_round(gross * rate_bp, 10000 + rate_bp)


def allocate(total: int, weights):
    """Split total across weights proportionally; remainder goes to largest shares. Sum is exact."""
    weights = [int(w) for w in weights]
    wsum = sum(weights)
    if not weights:
        return []
    if wsum == 0:
        out = [0] * len(weights)
        out[0] = total
        return out
    raw = [total * w for w in weights]
    shares = [r // wsum if total >= 0 else -((-r) // wsum) for r in raw]
    remainder = total - sum(shares)
    order = sorted(range(len(weights)), key=lambda i: -abs(weights[i]))
    step = 1 if remainder > 0 else -1
    i = 0
    while remainder != 0:
        shares[order[i % len(order)]] += step
        remainder -= step
        i += 1
    return shares

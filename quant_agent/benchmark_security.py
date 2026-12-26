"""Benchmark-only security identifiers; does not expand portfolio eligibility.

Keep four ASCII digits as the canonical Taiwan key for legacy compatibility.
Overseas keys are MARKET:SYMBOL. MARKET uses the explicitly supported issuer
suffix convention, NOT ISO country/currency codes (CH != ISO Switzerland).
Preserve symbol case, punctuation and leading zeros. No fuzzy matching.
"""

import re


# Namespace tokens observed in the existing official Uni mixed-holdings fixture.
# New adapters must explicitly map their source's market convention to these
# namespaces, or extend this contract with an unambiguous new namespace.
FOREIGN_MARKETS = frozenset({"US", "JP", "HK", "KS", "CH", "GY", "JT", "UW", "LN", "FP", "NA"})
# JT/UW/LN/FP/NA are observed Taishin suffix namespaces. Preserve the source
# venue distinction: do not guess that JT=JP or UW=US, or rewrite symbols.
SYMBOL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]*")


def normalize_benchmark_security_id(value: str) -> str:
    """Validate a stored identifier; normalize TW:2330 to legacy key 2330.

    Unqualified overseas symbols and source strings like 'NVDA US' are not
    stored identifiers. They need an explicit source adapter conversion.
    """
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("stock_ticker must be a security identifier string without surrounding whitespace")
    if re.fullmatch(r"[0-9]{4}", value):
        return value
    if re.fullmatch(r"[0-9]{4}\.TW", value, re.IGNORECASE):
        return value[:4]
    parts = value.split(":")
    if len(parts) == 2:
        market, symbol = parts
        if market == "TW" and re.fullmatch(r"[0-9]{4}", symbol):
            return symbol
        if market in FOREIGN_MARKETS and SYMBOL.fullmatch(symbol):
            return value
    raise ValueError(
        f"Invalid benchmark security identifier {value!r}: Taiwan requires four digits "
        "(or TW:dddd); overseas requires a supported MARKET:SYMBOL"
    )


def uni_security_id(raw: str, *, money_type: str) -> str:
    """Map the verified Uni PCF DetailCode convention, without currency inference.

    Uni's bare four-digit Taiwan rows must also carry NTD, as a consistency
    check. Non-Taiwan bare numeric rows are ambiguous and rejected. For all
    qualified rows the explicit market suffix, not MoneyType, supplies market.
    """
    if not isinstance(raw, str):
        raise ValueError("Uni DetailCode must be a string")
    value = raw.strip()  # Source cell padding only; preserve symbol contents.
    if re.fullmatch(r"[0-9]{4}", value):
        if money_type != "NTD":
            raise ValueError(f"Ambiguous Uni bare stock ticker {value!r}: missing verified Taiwan context")
        return value
    parts = value.split(" ")
    if len(parts) != 2:
        raise ValueError(f"Unknown Uni stock ticker format {raw!r}")
    symbol, suffix = parts
    market = "TW" if suffix == "TT" else suffix
    return normalize_benchmark_security_id(f"{market}:{symbol}")

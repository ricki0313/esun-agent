"""Fictional long-only profiles for local experiments."""
from datetime import date
from decimal import Decimal
from importlib.resources import files
import json


def settings(trade_date, *, imported=False):
    cfg = json.loads(files(__package__).joinpath("profile.json").read_text(encoding="utf8"))
    if imported:
        cfg["version"] = "final-session-range-v1"
        cfg.pop("effective_from")
    elif date.fromisoformat(trade_date) < date.fromisoformat(cfg["effective_from"]):
        raise ValueError("no profile for that trade date")
    for key in ("core_low", "core_high", "official_core", "normal_cap", "volatile_cap",
                "official_normal", "cash_warn", "cash_limit", "sector_cap", "sensitive_sector_cap"):
        cfg[key] = Decimal(cfg[key])
    if not (0 < cfg["core_low"] <= cfg["core_high"] <= cfg["official_core"] <= 1
            and 0 < cfg["volatile_cap"] <= cfg["normal_cap"] <= cfg["official_normal"] <= 1
            and cfg["min_count"] <= cfg["target_count"] <= cfg["max_count"] <= cfg["official_max"]
            and 0 <= cfg["cash_warn"] <= cfg["cash_limit"] <= 1):
        raise ValueError("inconsistent limits")
    ex = cfg["exercise"]
    if not (0 < ex["primary_rank"] < cfg["exit_rank"]
            and 0 < Decimal(ex["reserve"]) <= Decimal(ex["primary"]) <= cfg["volatile_cap"]):
        raise ValueError("invalid exercise bands")
    return cfg

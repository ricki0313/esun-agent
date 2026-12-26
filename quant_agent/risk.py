"""Validate actual deltas, post-fee limits, and independent sale authority."""
from collections import defaultdict
from decimal import Decimal
from .active_share import check_active_share
from .execution import encode_quantity, execute


def check(snapshot, ranks, cfg, targets, reasons):
    a, core = snapshot.account, cfg["core"]
    plan = execute(a, snapshot.prices, targets, prohibit_buys=True)
    if set(reasons) != set(a.shares):
        raise ValueError("reason coverage")
    for t, _, quantity in plan.orders:
        if t == core and reasons[t] == "core_cap":
            alternative = dict(targets)
            alternative[t] = encode_quantity(a.shares[t] - quantity + 1000, snapshot.prices[t], a.nav)
            other = execute(a, snapshot.prices, alternative, prohibit_buys=True)
            if other.weights[t] <= cfg["core_high"] or plan.weights.get(t, 0) < cfg["core_low"]:
                raise ValueError("invalid cap repair")
        elif not (t != core and reasons[t] == "rank_exit" and quantity == a.shares[t]
                  and ranks[t]["rank"] > cfg["exit_rank"] and snapshot.ages[t] >= cfg["min_age"]):
            raise ValueError("unapproved sale")
    warnings, active = exposure_limits(snapshot, ranks, cfg, plan)
    return plan, warnings, active


def exposure_limits(snapshot, ranks, cfg, plan):
    core = cfg["core"]
    if not cfg["min_count"] <= len(plan.shares) <= min(cfg["max_count"], cfg["official_max"]):
        raise ValueError("holding count")
    if not 0 <= plan.ratio <= cfg["cash_limit"]:
        raise ValueError("cash limit")
    sectors = defaultdict(Decimal)
    for t, w in plan.weights.items():
        if t == core:
            if w > min(cfg["official_core"], cfg["core_high"]):
                raise ValueError("core cap")
            continue
        cap = cfg["volatile_cap"] if ranks[t]["high_volatility"] else cfg["normal_cap"]
        if w > min(cfg["official_normal"], cap):
            raise ValueError("stock cap")
        sector = snapshot.sectors[t]
        sectors[sector] += w
        limit = cfg["sensitive_sector_cap"] if sector == "sensitive" else cfg["sector_cap"]
        if sectors[sector] > limit:
            raise ValueError("sector cap")
    active = check_active_share({t: float(w) for t, w in plan.weights.items()},
                                snapshot.benchmarks, cfg["min_active_share"])
    if len(active) != 30 or any(v["below_threshold"] for v in active.values()):
        raise ValueError("benchmark coverage or active share")
    warnings = []
    if plan.ratio >= cfg["cash_warn"]:
        warnings.append("cash_watch")
    if plan.weights.get(core, 0) < cfg["core_low"]:
        warnings.append("core_below_range_no_buy")
    return warnings, min(v["active_share"] for v in active.values())

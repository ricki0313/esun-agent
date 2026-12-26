"""Fictional entry-enabled exercise. Never applied to the restricted profile."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal as D
from math import isfinite
from statistics import stdev

from .agents import evidence, menu
from .config import settings
from .data import synthetic
from .execution import encode_quantity, execute, number
from .features import transform
from .performance import summary
from .portfolio import deferrals
from .risk import exposure_limits
from .selection import screen


def market_signal(history, latest, sector, adr):
    """Use the previous 20 session returns, expressed as fractions."""
    if len(history) != 20 or any(x is None for x in [*history, latest, sector, adr]):
        return {"state": "unknown"}
    if not all(type(x) in (float, int) and isfinite(x) for x in [*history, latest, sector, adr]):
        raise ValueError("invalid return")
    sigma = stdev(history)
    triggered = latest < -1.5 * sigma and (sector < 0 or adr < 0)
    return dict(state="veto" if triggered else "clear", sigma=sigma, threshold=-1.5 * sigma,
                history=list(history), latest=latest, sector=sector, adr=adr)


def market():
    sample = synthetic()
    shares = sample.account.shares.copy()
    shares["8040"] = shares.pop("8010")
    ages = dict.fromkeys(shares, 7)
    ages["8040"] = 2
    return replace(sample, account=replace(sample.account, shares=shares), ages=ages)


def choices(role, ticker, row, cfg):
    if row["held"]:
        return [menu(role, ticker, row, cfg)]
    if row["gate"] != "eligible":
        return [("exclude", row["gate"])]
    if role == "Bull":
        return [("support", "rank_band"), ("pass", "optional_entry")]
    if role == "Bear":
        return [("clear", "screened"), ("veto", "volatile")] if row["high_volatility"] else [
            ("clear", "screened"), ("pass", "optional_entry")]
    if role == "ResearchManager":
        if row["bull"]["choice"] != "support" or row["bear"]["choice"] != "clear":
            return [("exclude", "review_declined")]
        return [("approve", "reviewed"), ("exclude", "optional_entry")]
    if row["manager"]["choice"] != "approve":
        return [("exclude", "not_approved")]
    if role == "Risk":
        return [("allow", "screened"), ("deny", "optional_entry")]
    if row["risk"]["choice"] != "allow":
        return [("exclude", "risk_declined")]
    return [("existing", "reviewed"), ("half", "size_limit"), ("exclude", "optional_entry")]


def simulate(*, reviewer=None, signal=None, priority=None):
    """Only generated data may reach an optional provider through this entry point."""
    sample = market()
    cfg = settings(sample.trade_date)
    spec = cfg["exercise"]
    signal = signal if signal is not None else market_signal([.01, -.01] * 10, -.003, -.02, .01)
    if signal.get("state") not in ("clear", "veto", "unknown"):
        raise ValueError("unrecognized gate")
    if signal["state"] != "unknown":
        recomputed = market_signal(*(signal.get(k, []) for k in ("history", "latest", "sector", "adr")))
        if recomputed != signal:
            raise ValueError("signal drift")
    rows = transform(sample)
    ranks = screen(rows, cfg["screen"])
    account, held = sample.account, sample.account.shares
    core = cfg["core"]
    pool = {}
    for t, r in ranks.items():
        rank = r["rank"]
        if t not in held and rank > cfg["exit_rank"]:
            continue
        gate = ("held" if t in held else "market_block" if signal["state"] != "clear"
                else "overheated" if r["overheated"] else "eligible")
        pool[t] = dict(r, held=held.get(t, 0), age=sample.ages.get(t, 0), gate=gate,
                       price=sample.prices[t], sector=sample.sectors[t], date=sample.trade_date,
                       volatility=rows[t]["volatility"], signal=signal["state"],
                       signal_ref=evidence(signal),
                       band="primary" if rank <= spec["primary_rank"] else "reserve")
    log = {}

    def stage(role, inputs):
        options = {}
        for t, item in inputs.items():
            ref = evidence(dict(role=role, ticker=t, evidence=item))
            options[t] = [dict(ticker=t, ref=ref, choice=a, code=b)
                          for a, b in choices(role, t, item, cfg)]
        request = {t: {"data": item, "options": options[t]} for t, item in inputs.items()}
        if reviewer is None:
            result = [items[1] if role == "Bear" and items[0]["choice"] == "clear"
                      and inputs[t]["high_volatility"] else items[0] for t, items in options.items()]
        else:
            result = reviewer(role, deepcopy(request))
        if not isinstance(result, list) or len(result) != len(inputs):
            raise ValueError("missing reviews")
        answers = {}
        for row in result:
            if not isinstance(row, dict) or not isinstance(row.get("ticker"), str):
                raise ValueError("invalid response")
            t = row["ticker"]
            if t in answers or row not in options.get(t, []):
                raise ValueError("duplicate or unsupported review")
            answers[t] = row.copy()
        log[role] = dict(request=request, response=answers)
        return answers

    bull = stage("Bull", pool)
    bear = stage("Bear", {t: dict(x, bull=bull[t]) for t, x in pool.items()})
    manager = stage("ResearchManager", {t: dict(x, bull=bull[t], bear=bear[t])
                                        for t, x in pool.items()})
    exits = {t for t in held if manager[t]["choice"] == "exclude"}
    if exits != {t for t in held if t != core and ranks[t]["rank"] > cfg["exit_rank"]
                 and sample.ages[t] >= cfg["min_age"]}:
        raise ValueError("exit mismatch")
    eligible = [t for t in pool if t not in held and manager[t]["choice"] == "approve"]

    def allocate(risk=None, fm=None):
        survivors = set(held) - exits
        entries = {}
        for t in eligible:  # descending score, stable ticker ties
            if len(entries) + len(survivors) >= cfg["target_count"]:
                break
            if risk and risk[t]["choice"] != "allow":
                continue
            if fm and fm[t]["choice"] == "exclude":
                continue
            fraction = D(spec[pool[t]["band"]])
            if fm and fm[t]["choice"] == "half":
                fraction /= 2
            q = int(account.nav * fraction // (number(sample.prices[t]) * 1000)) * 1000
            if q:
                entries[t] = q
        deferred = deferrals(exits, len(survivors) + len(entries), cfg["min_count"], priority)
        qty = {**{t: held[t] for t in survivors | deferred}, **entries}
        targets = {t: encode_quantity(qty[t], sample.prices[t], account.nav) for t in sorted(qty)}
        plan = execute(account, sample.prices, targets, prohibit_buys=signal["state"] != "clear")
        if plan.shares != qty or any(
                (side == "BUY" and (t not in entries or q != entries[t] or t in held))
                or (side == "SELL" and (t not in exits - deferred or q != held[t]))
                for t, side, q in plan.orders):
            raise ValueError("unauthorized delta")
        warnings, active = exposure_limits(sample, ranks, cfg, plan)
        reasons = {t: ("plan_b" if t in deferred else "rank_exit" if t in exits
                       else pool[t]["band"] if t in entries else "core_range" if t == core
                       else "retain") for t in set(held) | set(entries)}
        return plan, targets, reasons, warnings, active

    def proposal(result, risk=None):
        plan, targets, reasons, _, _ = result
        return {t: dict(row, manager=manager[t], reason=reasons.get(t, "standby"),
                        risk=risk[t] if risk else None, target=targets.get(t, 0),
                        count=len(plan.shares), cash_ratio=str(plan.ratio),
                        defer_if_short=t in exits, minimum=cfg["min_count"], desired=cfg["target_count"],
                        entry_ceiling=spec[row["band"]] if t not in held else None)
                for t, row in pool.items()}

    risk = stage("Risk", proposal(allocate()))
    fm = stage("FundManager", proposal(allocate(risk), risk))
    plan, targets, reasons, warnings, active = allocate(risk, fm)
    return dict(mode="SYNTHETIC_OFFLINE" if reviewer is None else "SYNTHETIC_EXTERNAL_REVIEW",
                profile=spec["version"], universe=len(ranks), signal=signal, roles=log,
                trace=evidence(log), reasons=reasons, orders=plan.orders, actions=plan.actions,
                shares=plan.shares, targets=targets, warnings=warnings, min_active_share=active,
                core_weight=plan.weights[core], metrics=summary(sample, plan))

"""One user-supplied, point-in-time market and portfolio. No implicit file discovery."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from math import isfinite
import re

from .benchmark_security import normalize_benchmark_security_id
from .config import settings
from .data import Snapshot, synthetic
from .execution import Account
from .llm import decode
from .rotation import market_signal

FEATURES = {"foreign", "trust", "margin", "growth", "surprise", "high"}
STATUSES = {"normal", "attention", "disposition", "full_delivery", "halt"}
TOP = {"format", "as_of", "trade_date", "core", "account", "market", "benchmarks",
       "night", "retention_priority"}


@dataclass(frozen=True)
class Batch:
    sample: Snapshot
    cfg: dict
    evidence: dict
    signal: dict
    as_of: str
    priority: list
    mode: str


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(s):
    require(isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,47}", s),
            "expected short instrument, sector or evidence ID")
    return s


def amount(s):
    require(isinstance(s, str) and re.fullmatch(r"(?:0|[1-9]\d{0,14})(?:\.\d{1,8})?", s),
            "use an unsigned decimal string for money")
    return Decimal(s)


def scalar(x):
    return type(x) in (int, float) and isfinite(x)


def structure(x, keys, label):
    require(isinstance(x, dict) and set(x) == set(keys), "invalid fields in " + label)


def evidence(row):
    structure(row, {"source", "status", "eps4", "yoy3", "company_event", "reversal_exit", "poor_core_data", "weak_fundamentals"},
              "evidence")
    identifier(row["source"])
    require(row["status"] in STATUSES, "check eligibility before planning")
    for name in ("company_event", "reversal_exit", "poor_core_data", "weak_fundamentals"):
        require(type(row[name]) is bool, "expected a reviewed event flag")
    for key, length in (("eps4", 4), ("yoy3", 3)):
        seq = row[key]
        require(seq is None or (isinstance(seq, list) and len(seq) == length and
                                all(map(scalar, seq))), "invalid fundamentals")
    return row


def parse(raw):
    obj = decode(raw)
    require(isinstance(obj, dict), "expected market object")
    mode = obj.pop("mode", "normal")
    require(mode in ("normal", "final"), "invalid portfolio mode")
    structure(obj, TOP, "snapshot")
    require(obj["format"] == "market-v1", "unsupported input version")
    core = identifier(obj["core"])
    dates = [date.fromisoformat(obj[key]) for key in ("as_of", "trade_date")]
    require(dates[0] < dates[1], "use prior-session closing values")
    # The snapshot selects a policy independently of the system clock.
    cfg = settings(obj["trade_date"], imported=True)
    cfg["core"] = core
    if mode == "normal":
        cfg["version"] = "normal-trading-v1"
    market = obj["market"]
    require(isinstance(market, dict) and len(market) == 150 and core in market,
            "expected a complete 150-name universe including core")
    history, indicators, prices, sectors, facts = {}, {}, {}, {}, {}
    for t, item in market.items():
        identifier(t)
        require(isinstance(item, dict), "expected a market row")
        research = item.pop("research", {"score": None, "mean3": None})
        structure(research, {"score", "mean3"}, "research")
        require(all(v is None or (scalar(v) and -1 <= v <= 1) for v in research.values()),
                "invalid research score")
        structure(item, {"close", "adjusted", "indicators", "sector", "evidence"}, "market")
        prices[t] = amount(item["close"])
        require(prices[t] > 0, "invalid unadjusted close")
        series = item["adjusted"]
        require(isinstance(series, list) and len(series) >= 252
                and all(v is None or scalar(v) and v > 0 for v in series)
                and None not in series[-21:], "adjusted history")
        history[t] = series
        structure(item["indicators"], FEATURES, "indicators")
        indicators[t] = item["indicators"]
        require(all(v is None or scalar(v) for v in indicators[t].values()), "bad factor")
        sectors[t] = identifier(item["sector"])
        facts[t] = dict(evidence(item["evidence"]), research=research)
    a = obj["account"]
    structure(a, {"nav", "cash", "positions"}, "account")
    require(isinstance(a["positions"], dict) and a["positions"].keys() <= market.keys(),
            "holdings outside supplied universe")
    holdings, ages = {}, {}
    for t, position in a["positions"].items():
        structure(position, {"shares", "age", "verified_cost"}, "position")
        quantity, age = position["shares"], position["age"]
        require(type(quantity) is int and quantity > 0 and type(age) is int and age >= 0,
                "positive shares and completed session age required")
        holdings[t], ages[t] = quantity, age
        cost = position["verified_cost"]
        if cost is not None:
            require(amount(cost) > 0, "invalid verified cost")
        facts[t]["cost"] = cost
    account = Account(amount(a["nav"]), amount(a["cash"]), holdings)
    require(account.nav == account.cash + sum(prices[t] * n for t, n in holdings.items()),
            "tradable NAV does not reconcile")
    priority = obj["retention_priority"]
    require(isinstance(priority, list) and all(t in holdings and t != core for t in priority)
            and len(priority) == len(set(priority)), "invalid approved retention order")
    baskets = obj["benchmarks"]
    require(isinstance(baskets, dict) and len(baskets) == 30, "need 30 benchmark baskets")
    for name, basket in baskets.items():
        identifier(name)
        require(isinstance(basket, dict) and len(basket) >= 15, "incomplete benchmark")
        for t, weight in basket.items():
            normalize_benchmark_security_id(t) if ":" in t else identifier(t)
            require(scalar(weight) and 0 < weight <= 1, "invalid benchmark weight")
    night = obj["night"]
    if night is None:
        signal = {"state": "unknown"}
    else:
        structure(night, {"history", "latest", "sector", "adr"}, "night")
        require(isinstance(night["history"], list), "night history")
        signal = market_signal(**night)
    sample = Snapshot(obj["trade_date"], account, prices, history, indicators, ages, sectors, baskets)
    return Batch(sample, cfg, facts, signal, obj["as_of"], priority, mode)


def example(case="hold", *, mode="normal"):
    require(mode in ("normal", "final"), "invalid portfolio mode")
    sample = synthetic(case)
    if case == "hold":
        # Preserve the same NAV and form an eligible, unheld Top15 candidate.
        shares = sample.account.shares
        shares["8021"] = shares.pop("8010")
        sample.ages["8021"] = sample.ages.pop("8010")
    return dict(format="market-v1", mode=mode, trade_date=sample.trade_date, as_of="2030-02-01",
                core="8000", retention_priority=[], benchmarks=sample.benchmarks,
                night=dict(history=[.01, -.01]*10, latest=-.003, sector=-.02, adr=.01),
                account=dict(nav=str(sample.account.nav), cash=str(sample.account.cash),
                             positions={t: dict(shares=q, age=sample.ages[t], verified_cost=None)
                                        for t, q in sample.account.shares.items()}),
                market={t: dict(close=str(price), adjusted=sample.histories[t],
                                indicators=sample.indicators[t], sector=sample.sectors[t],
                                research=dict(score=.99 if t in ("8009", "8010") else .50,
                                              mean3=(.99 if t == "8009" else .50)
                                              if t in sample.account.shares else None),
                                evidence=dict(source="demo-"+t, status="normal",
                                              eps4=[1, 1, 1, 1], yoy3=[1, 1, 1],
                                              company_event=False, reversal_exit=False,
                                              poor_core_data=False, weak_fundamentals=False))
                        for t, price in sample.prices.items()})

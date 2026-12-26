"""Generate an in-memory market with artificial identifiers and no credentials."""
from dataclasses import dataclass
from decimal import Decimal
from .execution import Account


@dataclass(frozen=True)
class Snapshot:
    trade_date: str
    account: Account
    prices: dict
    histories: dict
    indicators: dict
    ages: dict
    sectors: dict
    benchmarks: dict


def synthetic(case="hold"):
    if case not in ("hold", "exit", "cap", "low"):
        raise ValueError("unknown example")
    size = 21 if case == "exit" else 20
    ticks = [str(8000 + i) for i in range(150)]
    prices = dict.fromkeys(ticks, 100)
    shares = {t: 37000 for t in ticks[:size]}
    shares[ticks[0]] = {"cap": 250000, "low": 130000}.get(case, 200000)
    nav = Decimal("100000000")
    account = Account(nav, nav - sum(shares.values()) * 100, shares)
    histories, indicators, sectors = {}, {}, {}
    for i, t in enumerate(ticks):
        # A single mature, weak holding. The others score above the exit band.
        quality = 0 if i == 1 else 150 - i
        slope = quality / 1000
        histories[t] = [100 - slope * (251 - j) +
                        (0 if j == 251 else ((j % 3) - 1) * i / 120)
                        for j in range(252)]
        indicators[t] = dict(foreign=quality, trust=quality, margin=-quality,
                             growth=quality / 100, surprise=quality, high=int(quality > 145))
        sectors[t] = "group-" + str(i % 5)
    benchmarks = {f"basket-{i}": {t: 0.04 for t in ticks[40 + i:55 + i]} for i in range(30)}
    return Snapshot("2030-02-04", account, prices, histories, indicators,
                    dict.fromkeys(shares, 7), sectors, benchmarks)

"""Small allocation arithmetic shared by portfolio stages; no decision execution."""

from decimal import Decimal
from dataclasses import dataclass


@dataclass(frozen=True)
class SectorLimits:
    exempt_ticker: str
    general_warning: Decimal
    general_max: Decimal
    semiconductor_labels: tuple[str, ...]
    semiconductor_warning: Decimal
    semiconductor_max: Decimal

    @classmethod
    def from_section(cls, section):
        cfg = section["sector_policy"]
        maximum = Decimal(str(section["portfolio_policy"]["max_sector_weight"]))
        warning = maximum - Decimal(str(section["risk_team"]["sector_warning_buffer"]))
        semi_warning = Decimal(str(cfg["semiconductor_warning_weight"]))
        semi_max = Decimal(str(cfg["semiconductor_max_weight"]))
        if not (0 <= warning < maximum <= 1 and 0 <= semi_warning < semi_max <= 1):
            raise ValueError("Sector warning must be below its maximum in [0,1]")
        labels = cfg["semiconductor_labels"]
        if not isinstance(labels, list) or not labels or any(not isinstance(s, str) or not s.strip() for s in labels):
            raise ValueError("semiconductor_labels must contain exact nonempty sector labels")
        return cls(section["tsmc"]["ticker"], warning, maximum,
                   tuple(s.strip().casefold() for s in labels), semi_warning, semi_max)

    def sector(self, value):
        # Exact configured aliases only, never infer a company's industry.
        if value and value.strip().casefold() in self.semiconductor_labels:
            return "semiconductor"
        return value or "unknown"

    def thresholds(self, sector):
        if self.sector(sector) == "semiconductor":
            return self.semiconductor_warning, self.semiconductor_max
        return self.general_warning, self.general_max


def stock_weight_limits(ticker, tokens, policy, tsmc, cap_map):
    special = ticker == tsmc.ticker
    limits = [("tsmc_max_weight" if special else "max_other_stock_weight",
               Decimal(str(tsmc.max_weight if special else policy.max_other_stock_weight)))]
    limits.extend((token, cap_map[token]) for token in dict.fromkeys(tokens))
    return limits


def weight_capacity(weight, ceiling):
    return max(Decimal(0), ceiling - weight)


def sector_weights(weights, sector_by_ticker, *, limits=None):
    totals = {}
    for ticker, weight in sorted(weights.items()):
        if limits is not None and ticker == limits.exempt_ticker:
            continue
        sector = sector_by_ticker.get(ticker) or "unknown"
        if limits is not None:
            sector = limits.sector(sector)
        totals[sector] = totals.get(sector, Decimal(0)) + Decimal(str(weight))
    return totals


def sector_capacity(ticker, weights, sectors, limits, *, new_buy=False, current_weights=None):
    """Sector-only capacity; None means exempt/unknown, not a stock cap."""
    sector = limits.sector(sectors.get(ticker))
    if ticker == limits.exempt_ticker or sector == "unknown":
        return None
    warning, maximum = limits.thresholds(sector)
    exposure = sector_weights(weights, sectors, limits=limits).get(sector, Decimal(0))
    if new_buy and current_weights is not None:
        current = sector_weights(current_weights, sectors, limits=limits).get(sector, Decimal(0))
        if current >= limits.general_warning:
            return Decimal(0)
    return weight_capacity(exposure, min(limits.general_warning, maximum) if new_buy else maximum)

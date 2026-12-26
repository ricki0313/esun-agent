"""Calculate single-day Active Share using caller-supplied weights only."""

from collections.abc import Mapping
from decimal import Decimal
from math import isfinite
from numbers import Real

from .benchmark_security import normalize_benchmark_security_id


ACTIVE_SHARE_POLICY = (
    "官方規則為連續 2 個交易日 Active Share <15% 才有取消資格風險；"
    "本專案為降低風險，採用單日即要求 >=15% 的更保守檢查。"
)


def _decimal_weights(weights, name):
    """Validate fractional weights without normalizing or adding holdings."""
    if not isinstance(weights, Mapping):
        raise ValueError(f"{name} must be a ticker-to-weight mapping")
    result = {}
    for ticker, weight in weights.items():
        if not isinstance(ticker, str) or not ticker:
            raise ValueError(f"{name} tickers must be nonempty strings")
        # Preserve legacy opaque keys used by callers/mock fixtures. Qualified
        # security IDs use the benchmark contract, including Taiwan aliases.
        # Eligibility of portfolio holdings remains the rule validator's job.
        if ":" in ticker:
            ticker = normalize_benchmark_security_id(ticker)
        if ticker in result:
            raise ValueError(f"{name}: duplicate security identifier after alias conversion: {ticker}")
        if (
            isinstance(weight, bool)
            or not isinstance(weight, Real)
            or not isfinite(weight)
            or not 0 <= weight <= 1
        ):
            raise ValueError(f"{name}[{ticker!r}] must be a finite weight between 0 and 1")
        result[ticker] = Decimal(str(weight))
    # Compare at the input float precision: e.g. x + (1 - x) may have a
    # decimal residual that still rounds to exactly 1.0. Keep weights intact.
    if float(sum(result.values(), Decimal(0))) > 1:
        raise ValueError(f"{name} total weight must not exceed 1")
    return result


def calculate_active_share(
    portfolio_weights: dict[str, float], benchmark_weights: dict[str, float]
) -> float:
    """Return 0.5 * sum(abs(portfolio - benchmark)) over full security IDs.

    Missing tickers have zero weight. Each mapping must have finite,
    nonnegative weights totaling at most 1; totals below 1 are accepted as
    supplied, without normalization or inferred cash. Invalid weights raise
    ValueError. Decimal arithmetic preserves decimal percentage boundaries.
    Overseas market prefixes are part of the key (JP:2330 != Taiwan 2330).
    TW:2330 and legacy 2330 refer to the same Taiwan security. No foreign-to-
    Taiwan or share-class/ADR equivalence is inferred.
    """
    portfolio = _decimal_weights(portfolio_weights, "portfolio_weights")
    benchmark = _decimal_weights(benchmark_weights, "benchmark_weights")
    difference = sum(
        (abs(portfolio.get(ticker, 0) - benchmark.get(ticker, 0))
         for ticker in portfolio.keys() | benchmark.keys()),
        Decimal(0),
    )
    return float(Decimal("0.5") * difference)


def check_active_share(
    portfolio_weights: dict[str, float],
    benchmarks: dict[str, dict[str, float]],
    threshold: float = 0.15,
) -> dict:
    """Return {ETF: {active_share: float, below_threshold: bool}} for one day.

    Compare each side's Top 15 by descending NAV weight, without renormalizing.
    Equal weights are ordered by full identifier for deterministic selection;
    this tie-break is a project convention, not an official tie-break ruling.
    The comparison is strictly less than threshold, so equality is not flagged.
    An empty benchmarks mapping returns {}; no multi-day state is maintained.
    """
    if (
        isinstance(threshold, bool)
        or not isinstance(threshold, Real)
        or not isfinite(threshold)
        or not 0 <= threshold <= 1
    ):
        raise ValueError("threshold must be finite and between 0 and 1")
    results = {}
    portfolio = top15_weights(portfolio_weights)
    for etf, benchmark_weights in benchmarks.items():
        try:
            active_share = calculate_active_share(portfolio, top15_weights(benchmark_weights))
        except ValueError as exc:
            raise ValueError(f"Cannot check benchmark {etf!r}: {exc}") from exc
        results[etf] = {
            "active_share": active_share,
            "below_threshold": active_share < threshold,
        }
    return results


def top15_weights(weights):
    """Validate all input weights, then take Top 15; never change NAV weights."""
    validated = _decimal_weights(weights, "weights")
    return {ticker: float(weight) for ticker, weight in
            sorted(validated.items(), key=lambda row: (-row[1], row[0]))[:15]}

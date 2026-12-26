"""Calculate latest per-stock factors from daily closing prices."""

import pandas as pd


FACTOR_COLUMNS = ["ticker", "momentum_20d", "momentum_60d", "volatility_20d"]
# Availability contract for the existing longest lag (60 sessions + latest).
# This does not change any factor formula or shorten a lookback.
REQUIRED_OBSERVATIONS = 61


def calculate_factors(price_df: pd.DataFrame) -> pd.DataFrame:
    """Return one row per ticker, using its latest date.

    Each input row represents one trading session. Momentum uses 20/60
    session lags; volatility uses 20 returns and sample std (ddof=1).
    Insufficient history produces NaN. Input is not modified. Dates must
    be parseable, ticker/date pairs unique, and closes finite and positive.
    Missing trading sessions are not inferred or filled.
    """
    required = ["ticker", "date", "close"]
    missing = set(required) - set(price_df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    prices = price_df.loc[:, required].copy()
    if prices[required].isna().any().any():
        raise ValueError("ticker, date and close must not contain missing values")
    prices["date"] = pd.to_datetime(prices["date"], errors="raise")
    if prices["date"].isna().any():
        raise ValueError("date must not contain missing values")
    prices["close"] = pd.to_numeric(prices["close"], errors="raise")
    if not (prices["close"].gt(0) & prices["close"].lt(float("inf"))).all():
        raise ValueError("close must contain finite, positive prices")
    if prices.duplicated(["ticker", "date"]).any():
        raise ValueError("Duplicate ticker/date pairs")

    rows = []
    for ticker, group in prices.groupby("ticker", sort=False, observed=True):
        closes = group.sort_values("date")["close"].reset_index(drop=True)
        returns = closes / closes.shift(1) - 1
        rows.append({
            "ticker": ticker,
            "momentum_20d": closes.iloc[-1] / closes.iloc[-21] - 1
            if len(closes) >= 21 else float("nan"),
            "momentum_60d": closes.iloc[-1] / closes.iloc[-61] - 1
            if len(closes) >= 61 else float("nan"),
            "volatility_20d": returns.iloc[-20:].std(ddof=1)
            if len(closes) >= 21 else float("nan"),
        })
    return pd.DataFrame(rows, columns=FACTOR_COLUMNS)

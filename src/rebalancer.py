"""Build rebalance orders from selected stocks and supplied account data."""

import pandas as pd

from src.order_calculator import calculate_order


def build_orders(
    selected_df: pd.DataFrame,
    current_holdings: dict[str, int],
    previous_nav: float,
    previous_close: dict[str, float],
) -> pd.DataFrame:
    """Return nonzero orders with positive shares and BUY/SELL sides.

    selected_df is the output of select_stocks(). previous_close maps tickers
    to closing prices for the previous trading day from market_data. Prices
    are required for selected stocks and all nonzero existing holdings.
    Unselected holdings target zero; absent holdings start at zero. Preserve
    selection order, then append exits in current_holdings order. Inputs are
    not modified; this function builds orders but does not submit them.
    """
    required = {"ticker", "weight"}
    missing = required - set(selected_df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if not selected_df.columns.is_unique:
        raise ValueError("selected_df column names must be unique")
    if not selected_df["ticker"].map(
        lambda ticker: isinstance(ticker, str) and bool(ticker)
    ).all() or not selected_df["ticker"].is_unique:
        raise ValueError("selected_df tickers must be nonempty, unique strings")
    if any(not isinstance(ticker, str) or not ticker for ticker in current_holdings):
        raise ValueError("current_holdings tickers must be nonempty strings")

    target_weights = dict(zip(selected_df["ticker"], selected_df["weight"]))
    for ticker, shares in current_holdings.items():
        if ticker not in target_weights and shares != 0:
            target_weights[ticker] = 0.0
    missing_prices = [ticker for ticker in target_weights if ticker not in previous_close]
    if missing_prices:
        raise ValueError(f"Missing previous_close for tickers: {missing_prices}")

    orders = []
    for ticker, target_weight in target_weights.items():
        current_shares = current_holdings.get(ticker, 0)
        try:
            result = calculate_order(
                target_weight=target_weight,
                previous_nav=previous_nav,
                previous_close=previous_close[ticker],
                current_shares=current_shares,
            )
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Cannot calculate order for ticker {ticker}: {exc}") from exc
        order_shares = result["order_shares"]
        if order_shares == 0:
            continue
        orders.append({
            "ticker": ticker,
            "target_weight": target_weight,
            "current_shares": current_shares,
            "target_shares": result["target_shares"],
            "side": "BUY" if order_shares > 0 else "SELL",
            "shares": abs(order_shares),
        })

    return pd.DataFrame(orders, columns=[
        "ticker", "target_weight", "current_shares", "target_shares", "side", "shares",
    ]).astype({
        "target_weight": "float64",
        "current_shares": "int64",
        "target_shares": "int64",
        "shares": "int64",
    })

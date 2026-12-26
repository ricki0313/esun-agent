"""Shared T-1 pre-trade cash estimate; never a settlement or fill simulator."""
from decimal import Decimal


def estimate_cash_amounts(buy_value, sell_value, cash=None, nav=None):
    """Existing engine formula, in Decimal, without minimum fees or rounding.

    Callers validate monetary inputs/orders before aggregating. Optional cash
    and NAV preserve the validator's partial-metric behavior on invalid state.
    """
    net_flow = buy_value - sell_value
    amounts = {"buy_value": buy_value, "sell_value": sell_value, "net_flow": net_flow}
    amounts.update(buy_fee=buy_value * Decimal("0.001425"),
                   sell_fee=sell_value * Decimal("0.001425"),
                   sell_transaction_tax=sell_value * Decimal("0.003"))
    costs = amounts["buy_fee"] + amounts["sell_fee"] + amounts["sell_transaction_tax"]
    if cash is not None:
        amounts["estimated_cash"] = cash - net_flow - costs
        if nav is not None:
            amounts["estimated_cash_pct"] = amounts["estimated_cash"] / nav
    return amounts

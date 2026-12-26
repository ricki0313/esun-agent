"""Pre-trade exposure and friction, separate from settled performance."""
from .execution import number


def summary(snapshot, plan):
    total = sum(q * number(snapshot.prices[t]) for t, _, q in plan.orders)
    if snapshot.account.nav - plan.fees != plan.nav:
        raise ValueError("valuation does not reconcile")
    return dict(gross_traded=total, turnover=total / snapshot.account.nav,
                estimated_fees=plan.fees, projected_cash=plan.cash, cash_ratio=plan.ratio,
                projected_nav=plan.nav, holdings=len(plan.shares))


def settled_returns(nav_series):
    """Time-ordered positive settled NAV observations without external flows."""
    values = [number(v) for v in nav_series]
    if len(values) < 2 or min(values) <= 0:
        raise ValueError("at least two positive NAVs required")
    peak, drawdown = values[0], number(0)
    for value in values:
        peak = max(peak, value)
        drawdown = min(drawdown, value / peak - 1)
    return {"return": values[-1] / values[0] - 1, "max_drawdown": drawdown}

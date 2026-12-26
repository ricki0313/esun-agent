"""Independent reconstruction from public, already-decided order fields."""
from .execution import encode_quantity, execute, number


def audit_plan(account, prices, decisions, unchanged, orders, *, prohibit_buys):
    """Never use supplied quantities to construct targets. Validate order links last."""
    if not isinstance(prohibit_buys, bool):
        raise ValueError("missing buy policy")
    targets, actions, ids = {}, {}, {}
    for ticker in unchanged:
        if ticker in actions or account.shares.get(ticker, 0) <= 0:
            raise ValueError("invalid held ticker")
        targets[ticker] = encode_quantity(account.shares[ticker], prices[ticker], account.nav)
        actions[ticker] = "HOLD"
    for row in decisions:
        t, ref = row["ticker"], row["decision_id"]
        if t in actions or not ref or ref in ids:
            raise ValueError("duplicate decision")
        actions[t] = row["action"]
        ids[ref] = t
        w = number(row["target_weight"])
        if w:
            targets[t] = w
        elif actions[t] != "SELL_ALL":
            raise ValueError("zero target")
    if not set(account.shares).issubset(actions):
        raise ValueError("held ticker missing")
    plan = execute(account, prices, targets, prohibit_buys=prohibit_buys)
    if plan.actions != actions:
        raise ValueError("decision inconsistent with delta")
    seen = []
    for row in orders:
        t, q = row["ticker"], row["shares"]
        if ids.get(row["decision_ref"]) != t or type(q) is not int or q <= 0 or q % 1000:
            raise ValueError("invalid order reference or quantity")
        seen.append((t, row["side"], q))
    if sorted(seen) != list(plan.orders):
        raise ValueError("order mismatch")
    return plan

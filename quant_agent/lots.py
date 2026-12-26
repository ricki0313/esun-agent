"""Calculate whole-lot orders from target portfolio weights."""

from decimal import Decimal
from numbers import Integral, Real


def calculate_order(
    target_weight: float,
    previous_nav: float,
    previous_close: float,
    current_shares: int,
) -> dict:
    """Return target_shares, signed order_shares, and action (BUY/SELL/None).

    None as the action means no order. Current holdings must be a nonnegative
    multiple of 1000 so the exact difference also satisfies the lot size.
    Invalid inputs raise ValueError. Decimal inputs retain the original JSON
    number's decimal meaning. Legacy float callers use their serialized decimal
    spelling, never the binary ratio. Integer arithmetic floors the exact ratio
    without Decimal context rounding, intermediate float arithmetic or epsilon.
    """
    exact = []
    for name, value in (
        ("target_weight", target_weight),
        ("previous_nav", previous_nav),
        ("previous_close", previous_close),
    ):
        if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
            raise ValueError(f"{name} must be finite and nonnegative")
        number = value if isinstance(value, Decimal) else Decimal(str(value))
        if not number.is_finite() or number < 0:
            raise ValueError(f"{name} must be finite and nonnegative")
        exact.append(number)
    if previous_close == 0:
        raise ValueError("previous_close must be positive")
    if (
        isinstance(current_shares, bool)
        or not isinstance(current_shares, Integral)
        or current_shares < 0
        or current_shares % 1000 != 0
    ):
        raise ValueError("current_shares must be a nonnegative integer multiple of 1000")

    (wn, wd), (nn, nd), (pn, pd) = (value.as_integer_ratio() for value in exact)
    target_shares = (wn * nn * pd // (wd * nd * pn * 1000)) * 1000
    order_shares = target_shares - int(current_shares)
    action = "BUY" if order_shares > 0 else "SELL" if order_shares < 0 else None
    return {
        "target_shares": target_shares,
        "order_shares": order_shares,
        "action": action,
    }

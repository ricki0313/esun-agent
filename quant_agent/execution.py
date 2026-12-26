"""One exact, fee-aware execution kernel for projections and replay."""
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import floor, inf, nextafter

from .costs import estimate_cash_amounts
from .lots import calculate_order


def number(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("nonfinite amount")
    return result


@dataclass(frozen=True)
class Account:
    nav: Decimal
    cash: Decimal
    shares: dict[str, int]

    def __post_init__(self):
        if self.nav <= 0 or self.cash < 0:
            raise ValueError("invalid capital")
        for quantity in self.shares.values():
            if type(quantity) is not int or quantity < 0 or quantity % 1000:
                raise ValueError("invalid quantity")


@dataclass(frozen=True)
class Projection:
    shares: dict
    orders: tuple
    actions: dict
    fees: Decimal
    cash: Decimal
    nav: Decimal
    weights: dict

    @property
    def ratio(self):
        return self.cash / self.nav


def encode_quantity(quantity, price, nav):
    """Serialize an already fixed lot, never increase an approved weight ceiling."""
    w = float(number(price) * quantity / nav)
    for _ in range(8):
        if lot_paths(w, nav, price) == (quantity,) * 3:
            return w
        w = nextafter(w, inf)
    raise ArithmeticError("quantity cannot be encoded")


def lot_paths(weight, nav, price):
    w, p = number(weight), number(price)
    if not 0 <= w <= 1 or p <= 0:
        raise ValueError("invalid target or price")
    exact = Fraction(w) * Fraction(nav) // (1000 * Fraction(p)) * 1000
    binary = floor(float(w) * float(nav) / float(p) / 1000) * 1000
    decimal = calculate_order(float(w), float(nav), float(p), 0)["target_shares"]
    return exact, binary, decimal


def execute(account, prices, targets, *, prohibit_buys):
    """Targets include all positive positions. Missing held names mean full exit."""
    shares, actions, orders = {}, {}, []
    buy = sell = gross = Decimal(0)
    for ticker in sorted(set(targets) | set(account.shares)):
        old = account.shares.get(ticker, 0)
        price = number(prices[ticker])
        paths = lot_paths(targets.get(ticker, 0), account.nav, price)
        if len(set(paths)) != 1:
            raise ArithmeticError(f"lot boundaries disagree for {ticker}")
        quantity = paths[0]
        if ticker in targets and not quantity:
            raise ValueError("zero-lot position")
        delta = quantity - old
        if prohibit_buys and delta > 0:
            raise ValueError("buy prohibited")
        if quantity:
            shares[ticker] = quantity
            gross += quantity * price
        if not delta:
            if old:
                actions[ticker] = "HOLD"
            continue
        if delta > 0:
            actions[ticker] = "ADD" if old else "BUY"
            buy += delta * price
        else:
            actions[ticker] = "TRIM" if quantity else "SELL_ALL"
            sell -= delta * price
        orders.append((ticker, "BUY" if delta > 0 else "SELL", abs(delta)))
    amounts = estimate_cash_amounts(buy, sell, account.cash, account.nav)
    fees = sum(amounts[k] for k in ("buy_fee", "sell_fee", "sell_transaction_tax"))
    cash = amounts["estimated_cash"]
    nav = cash + gross
    if nav <= 0:
        raise ValueError("nonpositive projected NAV")
    weights = {k: q * number(prices[k]) / nav for k, q in shares.items()}
    return Projection(shares, tuple(orders), actions, fees, cash, nav, weights)

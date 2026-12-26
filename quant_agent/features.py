"""Adjusted history is separate from transaction prices."""
from math import fsum, isfinite
from statistics import stdev


def transform(snapshot, *, partial=False):
    keys = set(snapshot.histories)
    if not keys or keys != snapshot.prices.keys() or keys != snapshot.indicators.keys():
        raise ValueError("universe mismatch")
    rows = {}
    for t, series in snapshot.histories.items():
        if (len(series) < 252 or None in (series[-21:] if partial else series) or
                any(not isfinite(p) or p <= 0 for p in series if p is not None or not partial)):
            raise ValueError("positive adjusted history required")
        close = series[-1]
        ma20 = fsum(series[-20:]) / 20
        ma60 = None if None in series[-60:] else fsum(series[-60:]) / 60
        rows[t] = dict(snapshot.indicators[t], momentum_skip=None if None in series[-66:-5] else series[-6] / series[-66] - 1,
                       price60=close / ma60 - 1 if ma60 else None,
                       ma_ratio=ma20 / ma60 - 1 if ma60 else None,
                       distance_high=None if None in series[-252:] else close / max(series[-252:]) - 1,
                       distance20=close / ma20 - 1,
                       volatility=stdev(b / a - 1 for a, b in zip(series[-21:-1], series[-20:])))
    return rows

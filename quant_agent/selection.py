"""Cross-sectional screening. All inputs must belong to the same vintage."""
from bisect import bisect_left, bisect_right
from math import fsum, isfinite


def percentiles(values, *, higher_is_better=True, missing_score=50.0):
    signed = {}
    for ticker, v in sorted(values.items()):
        if v is not None:
            if isinstance(v, bool) or not isinstance(v, (float, int)) or not isfinite(v):
                raise ValueError("invalid screening input")
            signed[ticker] = v if higher_is_better else -v
    ordered = sorted(signed.values())
    result = {}
    for ticker in sorted(values):
        if ticker not in signed:
            result[ticker] = missing_score
            continue
        v = signed[ticker]
        average_rank = (bisect_left(ordered, v) + 1 + bisect_right(ordered, v)) / 2
        result[ticker] = average_rank / len(ordered) * 100
    return result


def aggregate(pct, categories, ticker, weights):
    scores = {group: fsum(pct[k][ticker] for k in fields) / len(fields)
              for group, fields in categories.items()}
    base = fsum(scores[group] * weight for group, weight in weights.items())
    return scores, min(100.0, max(0.0, base))


def ranked(scores):
    if not all(isfinite(v) for v in scores.values()):
        raise ValueError("nonfinite score")
    return sorted(scores, key=lambda t: (-scores[t], t))


def screen(features, config):
    groups = config["groups"]
    fields = [k for group in groups.values() for k in group]
    pct = {k: percentiles({t: f[k] for t, f in features.items()},
                          higher_is_better=k not in config["inverse"],
                          missing_score=config["missing_score"])
           for k in fields + ["volatility", "distance20"]}
    scores = {t: aggregate(pct, groups, t, config["weights"])[1] for t in features}
    return {t: dict(rank=i, score=scores[t],
                    high_volatility=pct["volatility"][t] > config["top_percentile"],
                    overheated=pct["distance20"][t] > config["top_percentile"])
            for i, t in enumerate(ranked(scores), 1)}

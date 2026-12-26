"""A deterministic, fully disclosed test double for five role contracts."""
from hashlib import sha256
import json


def evidence(row):
    raw = json.dumps(row, sort_keys=True, allow_nan=False).encode()
    return sha256(raw).hexdigest()


def menu(role, ticker, item, cfg):
    if not item["held"]:
        return "exclude", "no_entry"
    if role in ("Risk", "FundManager"):
        if item["reason"] not in ("rank_exit", "core_cap", "retain", "plan_b", "core_range"):
            raise ValueError("unapproved proposal")
        return "existing", item["reason"]
    if ticker == cfg["core"]:
        return "retain", "independent_core"
    if item["rank"] > cfg["exit_rank"] and item["age"] >= cfg["min_age"]:
        return "exclude", "rank_exit"
    if role == "Bull":
        return "retain", "rank_or_age"
    if role == "Bear" and item["high_volatility"]:
        return "retain", "review_cap"
    return "retain", "no_exit_authority"


def validate(response, requests, role, cfg):
    if len(response) != len(requests) or {r["ticker"] for r in response} != set(requests):
        raise ValueError("coverage mismatch")
    for row in response:
        t = row["ticker"]
        item = requests[t]
        choice, code = menu(role, t, item, cfg)
        if row != dict(ticker=t, choice=choice, code=code, ref=evidence(item)):
            raise ValueError("choice, reason or evidence mismatch")


def review(role, requests, cfg):
    result = []
    for ticker, row in sorted(requests.items()):
        choice, code = menu(role, ticker, row, cfg)
        result.append(dict(ticker=ticker, choice=choice, code=code, ref=evidence(row)))
    validate(result, requests, role, cfg)
    return {r["ticker"]: r for r in result}

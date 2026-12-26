"""Plan B never changes ranks, splits exits, or invents a priority."""
from .execution import encode_quantity, execute


def deferrals(eligible, count_after_exits, minimum, priority=None):
    needed = max(0, minimum - count_after_exits)
    if needed > len(eligible):
        raise ValueError("mandatory exits leave too few holdings")
    if not needed:
        return set()
    if needed == len(eligible):
        return set(eligible)
    if not priority or len(priority) != len(set(priority)) or not set(eligible).issubset(priority):
        raise ValueError("explicit retention priority required")
    return set(sorted(eligible, key=priority.index)[:needed])


def propose(snapshot, ranks, cfg, reviews, *, priority=None):
    account = snapshot.account
    held = account.shares
    core = cfg["core"]
    eligible = {t for t in held if t != core
                and ranks[t]["rank"] > cfg["exit_rank"] and snapshot.ages[t] >= cfg["min_age"]}
    if eligible != {t for t in held if reviews[t]["choice"] == "exclude"}:
        raise ValueError("manager and rank authority differ")
    deferred = deferrals(eligible, len(held) - len(eligible), cfg["min_count"], priority)
    quantities = {t: q for t, q in held.items() if t not in eligible - deferred}
    reasons = {t: ("plan_b" if t in deferred else "rank_exit" if t in eligible
                   else "core_range" if t == core else "retain") for t in held}
    while True:
        targets = {t: encode_quantity(q, snapshot.prices[t], account.nav)
                   for t, q in quantities.items()}
        outcome = execute(account, snapshot.prices, targets, prohibit_buys=True)
        if outcome.weights.get(core, 0) <= cfg["core_high"]:
            break
        if quantities[core] <= 1000:
            raise ValueError("no valid whole-lot core repair")
        quantities[core] -= 1000
        reasons[core] = "core_cap"
    if reasons.get(core) == "core_cap" and outcome.weights[core] < cfg["core_low"]:
        raise ValueError("core repair overshoots")
    return targets, reasons

"""Normal portfolio sizing. Proposals are immutable upper bounds for later reviews."""
from decimal import Decimal as D

from .execution import encode_quantity, execute, number


def gate(batch, ranks, t):
    s, cfg = batch.sample, batch.cfg
    fact = batch.evidence[t]
    core = t == cfg["core"]
    if batch.mode == "final":
        return "final_no_buy"
    if batch.signal["state"] == "veto":
        return "night_veto"
    if core and batch.signal["state"] != "clear":
        return "core_unknown_night"
    if fact["status"] != "normal":
        return fact["status"]
    if fact["company_event"] or fact["reversal_exit"]:
        return "special_event"
    if ranks[t]["overheated"]:
        return "overheated"
    if fact["eps4"] is None or fact["yoy3"] is None:
        return "unverified_fundamentals"
    if sum(number(x) for x in fact["eps4"]) < 0 and all(v < 0 for v in fact["yoy3"]):
        return "landmine"
    if not core:
        if fact["research"]["score"] is None:
            return "missing_research"
        upper = cfg["normal"]["primary_rank"] if t in s.account.shares else cfg["exit_rank"]
        if ranks[t]["rank"] > upper:
            return "outside_buy_pool"
    return "eligible"


def increase(batch, ranks, quantities, reasons, exits, ceilings):
    """Size whole-lot purchases against the book after exits. Never sell to fund a buy."""
    s, cfg = batch.sample, batch.cfg
    spec = cfg["normal"]
    held, nav, core = s.account.shares, s.account.nav, cfg["core"]
    eligible = {t for t in ranks if t not in exits and gate(batch, ranks, t) == "eligible"
                and (ceilings is None or ceilings.get(t, 0) > held.get(t, 0))}
    scores = {t: f["research"] for t, f in batch.evidence.items()}
    primary = {t for t in ranks if t != core and ranks[t]["rank"] <= spec["primary_rank"]}

    def order(t):
        return (t not in primary, -scores[t]["score"], t)

    mature = {t for t in held if s.ages[t] >= spec["history_age"]}
    complete = [t for t in primary if scores[t]["mean3"] is not None
                and scores[t]["score"] is not None]
    high = set(sorted(complete, key=lambda t: (-scores[t]["mean3"], t))[:spec["high_count"]])

    def sector_value(t, book):
        return sum(s.prices[k]*q for k, q in book.items()
                   if k != core and s.sectors[k] == s.sectors[t])

    def propose(t):
        old = held.get(t, 0)
        if not old and len(quantities) >= cfg["target_count"]:
            return
        price = s.prices[t]
        if t == core:
            target, cap, reason = D(spec["core_target"]), cfg["core_high"], "core_target"
        else:
            if not old and max(sector_value(t, held), sector_value(t, quantities)) >= (
                    D(spec["sector_entry_stop"])*nav):
                return
            band = "high" if t in high and t in mature else "medium" if t in primary else "low"
            cap = cfg["volatile_cap"] if ranks[t]["high_volatility"] else cfg["normal_cap"]
            if batch.evidence[t]["weak_fundamentals"] or batch.evidence[t]["poor_core_data"]:
                cap = min(cap, D("0.03"))
            if not old and batch.signal["state"] == "unknown":
                cap = min(cap, D(spec["low"]))
            target = min(cap, D(spec[band]))
            reason = "reserve_entry" if t not in primary else "top15_" + band
        if old and target*nav - old*price < D(spec["deadband"])*nav:
            return
        desired = int(target*nav // (1000*price))
        if ceilings is not None:
            desired = min(desired, ceilings[t] // 1000)
        lower, upper = old // 1000, desired
        if upper <= lower:
            return
        fixed = {k: encode_quantity(q, s.prices[k], nav) for k, q in quantities.items() if k != t}

        def fits(lots):
            targets = dict(fixed)
            targets[t] = encode_quantity(lots*1000, price, nav)
            test = execute(s.account, s.prices, targets, prohibit_buys=False)
            if test.cash < D(spec["cash_target"])*test.nav or test.weights[t] > cap:
                return False
            # A fee on one purchase changes the denominator for every holding.
            sectors = {}
            for name, weight in test.weights.items():
                if name == core:
                    if weight > cfg["core_high"]:
                        return False
                    continue
                bound = cfg["volatile_cap"] if ranks[name]["high_volatility"] else cfg["normal_cap"]
                fact = batch.evidence[name]
                if fact["poor_core_data"] or fact["weak_fundamentals"]:
                    bound = min(bound, D("0.03"))
                if weight > min(bound, cfg["official_normal"]):
                    return False
                sector = s.sectors[name]
                sectors[sector] = sectors.get(sector, D(0)) + weight
                limit = cfg["sensitive_sector_cap"] if sector == "sensitive" else cfg["sector_cap"]
                if sectors[sector] > limit:
                    return False
            return True

        while lower < upper:
            mid = (lower + upper + 1) // 2
            if fits(mid):
                lower = mid
            else:
                upper = mid - 1
        if lower * 1000 <= old:
            return
        if old and (lower * 1000 - old) * price < D(spec["deadband"])*nav:
            return
        quantities[t] = lower * 1000
        reasons[t] = reason

    if core in eligible:
        propose(core)
    for t in sorted(eligible - set(held) - {core}, key=order):
        propose(t)
    for t in sorted(eligible.intersection(held) - {core}, key=order):
        propose(t)

"""One offline entry point. All intermediate role inputs are inspectable."""
from .config import settings
from .agents import review, evidence
from .features import transform
from .selection import screen
from .portfolio import propose
from .risk import check
from .performance import summary


def run(snapshot):
    cfg = settings(snapshot.trade_date)
    ranks = screen(transform(snapshot), cfg["screen"])
    held = snapshot.account.shares
    book = {t: dict(r, held=held.get(t, 0), age=snapshot.ages.get(t, 0),
                    date=snapshot.trade_date, no_buys=True, profile=cfg["version"])
            for t, r in ranks.items() if r["rank"] <= cfg["exit_rank"] or t in held or t == cfg["core"]}
    log = {}

    def stage(role, inputs):
        answers = review(role, inputs, cfg)
        log[role] = dict(request=inputs, response=answers)
        return answers

    bull = stage("Bull", book)
    bear = stage("Bear", {t: dict(row, bull=bull[t]) for t, row in book.items()})
    manager = stage("ResearchManager", {t: dict(row, bull=bull[t], bear=bear[t])
                                        for t, row in book.items()})
    targets, reasons = propose(snapshot, ranks, cfg, manager)
    proposal = {t: dict(book[t], reason=reasons[t], weight=targets.get(t, 0),
                        manager=manager[t], count=len(targets)) for t in held}
    check(snapshot, ranks, cfg, targets, reasons)
    risk = stage("Risk", proposal)
    check(snapshot, ranks, cfg, targets, reasons)
    stage("FundManager", {t: dict(row, risk=risk[t]) for t, row in proposal.items()})
    plan, warnings, active = check(snapshot, ranks, cfg, targets, reasons)
    return dict(mode="SYNTHETIC_OFFLINE", profile=cfg["version"], universe=len(ranks),
                roles=log, trace=evidence(log), reasons=reasons, orders=plan.orders,
                actions=plan.actions, shares=plan.shares, targets=targets, warnings=warnings,
                min_active_share=active, core_weight=plan.weights.get(cfg["core"], 0),
                metrics=summary(snapshot, plan))

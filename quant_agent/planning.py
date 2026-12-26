"""Review user portfolios with normal or restricted permissions."""
from copy import deepcopy
from hashlib import sha256
from math import sqrt
import json

from .agents import evidence
from .execution import encode_quantity, execute, number
from .features import transform
from .importer import parse, require
from .llm import decode
from .performance import summary
from .portfolio import deferrals
from .normal import gate, increase
from .risk import exposure_limits
from .selection import screen
from .verification import audit_plan

ROLES = ("Bull", "Bear", "ResearchManager", "Risk", "FundManager")


def evaluate(batch, ticker, rank, sigma):
    """Require verified event evidence before accepting an exceptional full exit."""
    sample, cfg = batch.sample, batch.cfg
    fact = batch.evidence[ticker]
    age = sample.ages[ticker]
    core = ticker == cfg["core"]
    mature = age >= cfg["min_age"]
    outside = rank > cfg["exit_rank"] and not core
    eps, yoy = fact["eps4"], fact["yoy3"]
    loss = None if eps is None else sum(number(x) for x in eps) < 0
    decline = None if yoy is None else all(x < 0 for x in yoy)
    landmine = (False if False in (loss, decline) else
                None if None in (loss, decline) else True)
    limit = -2 * sigma * sqrt(age)
    cost = fact["cost"]
    pnl = float(sample.prices[ticker] / number(cost) - 1) if cost else None
    stop = None if pnl is None else outside and 0 < age < cfg["min_age"] and pnl < limit
    status = fact["status"]
    weight = sample.prices[ticker] * sample.account.shares[ticker] / sample.account.nav
    flags = dict(landmine=landmine, restricted=status in ("disposition", "full_delivery", "halt"),
                 company_event=fact["company_event"], reversal_exit=fact["reversal_exit"],
                 official_cap=weight > (cfg["official_core"] if core else cfg["official_normal"]),
                 stop_loss=stop)
    reasons = [name for name, yes in flags.items() if yes and name != "official_cap"]
    # An official-limit issue cannot be solved by guessing a sale. Special events
    # need transaction-specific documents outside the compact input contract.
    require(not flags["official_cap"] or core, "ordinary official cap needs review: " + ticker)
    require(status != "halt", "suspended trading requires review: " + ticker)
    require(not flags["company_event"] and not flags["reversal_exit"],
            "special action and evidence need review: " + ticker)
    require(not core or not reasons, "core event requires independent review: " + ticker)
    if "restricted" in reasons:
        raise ValueError("verify restricted-sale eligibility and quantity: " + ticker)
    return dict(rank_exit=outside and mature, exceptions=flags, authorized_exits=reasons,
                return_on_cost=pnl, stop_boundary=limit, source=fact["source"], poor_core_data=fact["poor_core_data"],
                weak_fundamentals=fact["weak_fundamentals"],
                status=status, actual_weight=str(weight))


def allocate(batch, ranks, findings, ceilings=None):
    s, cfg = batch.sample, batch.cfg
    core = cfg["core"]
    held = s.account.shares
    exceptional = {t for t in held if findings[t]["authorized_exits"]}
    ordinary = {t for t in held if findings[t]["rank_exit"]} - exceptional
    exclusions = ordinary | exceptional
    veto = batch.mode == "final" or batch.signal["state"] == "veto"
    # Deferrals put real holdings back on the book. Re-size against their cost,
    # never against cash from an exit that was not executed.
    deferred = set()
    for _ in range(len(ordinary) + 1):
        quantities = {t: q for t, q in held.items() if t not in exclusions or t in deferred}
        reasons = {t: findings[t]["authorized_exits"][0] if t in exceptional else
                   "plan_b" if t in deferred else "rank_exit" if t in ordinary else
                   "core_range" if t == core else "retain" for t in held}
        if not veto:
            increase(batch, ranks, quantities, reasons, exclusions, ceilings)
        needed = deferrals(ordinary, len(quantities) - len(deferred), cfg["min_count"],
                           batch.priority)
        if needed == deferred:
            break
        require(deferred < needed, "unstable deferral selection")
        deferred = needed
    else:
        raise ValueError("unresolved portfolio floor")

    def project():
        targets = {t: encode_quantity(q, s.prices[t], s.account.nav)
                   for t, q in quantities.items()}
        plan = execute(s.account, s.prices, targets, prohibit_buys=veto)
        require(plan.shares == quantities, "lot conversion changed shares")
        return targets, plan

    targets, plan = project()
    if plan.weights.get(core, 0) > cfg["core_high"]:
        # Joint fees include all non-core sales. Find the largest feasible remaining lot.
        lo, hi = 0, quantities[core] // 1000
        while hi - lo > 1:
            k = (lo + hi) // 2
            quantities[core] = k * 1000
            _, candidate = project()
            if candidate.weights[core] > cfg["core_high"]:
                hi = k
            else:
                lo = k
        require(lo > 0, "core repair impossible")
        quantities[core] = hi * 1000
        require(project()[1].weights[core] > cfg["core_high"], "excessive repair")
        quantities[core] = lo * 1000
        targets, plan = project()
        require(cfg["core_low"] <= plan.weights[core] <= cfg["core_high"], "core overshoot")
        reasons[core] = "core_cap"

    for t, side, quantity in plan.orders:
        require(quantity > 0 and quantity % 1000 == 0, "lot veto")
        if side == "BUY":
            require(plan.ratio >= number(cfg["normal"]["cash_target"]), "purchase budget")
            require(not veto and gate(batch, ranks, t) == "eligible", "unapproved purchase")
            require(ceilings is None or plan.shares[t] <= ceilings[t], "review ceiling")
            if t in held:
                require(quantity * s.prices[t] >= s.account.nav * number(cfg["normal"]["deadband"]),
                        "addition inside deadband")
        elif t != core:
            require(quantity == held[t] and t in exceptional | (ordinary - deferred),
                    "unsupported sale")
        else:
            require(reasons[t] == "core_cap", "unsupported core trim")
    if veto:
        require(all(q <= held.get(t, 0) for t, q in plan.shares.items()), "no additions")
    warnings, active = exposure_limits(s, ranks, cfg, plan)
    for t, weight in plan.weights.items():
        facts = batch.evidence[t]
        if t != core and (facts["poor_core_data"] or facts["weak_fundamentals"]):
            require(weight <= number("0.03"), "independent 3% cap needs review: " + t)
    return targets, plan, reasons, warnings, active


def _stage(role, inputs, reviewer, log):
    request = {}
    for t, row in sorted(inputs.items()):
        ref = evidence({"role": role, "ticker": t, "input": row})
        code = row["reason"]
        purchase = row["after"] > row["shares"]
        action = ("existing" if role in ROLES[-2:] else
                  "new_buy" if purchase and not row["shares"] else
                  "add" if purchase else "exclude" if not row["after"] else "retain")
        options = [dict(ticker=t, choice=action, code=code, ref=ref),
                   dict(ticker=t, choice="review", code="check_evidence", ref=ref)]
        if purchase:
            require(not row["no_buys"] and row["purchase_gate"] == "eligible", "buy menu")
            options.append(dict(ticker=t, choice="decline", code="decline_purchase", ref=ref))
        request[t] = dict(data=row, options=options)
    answers = ([v["options"][0] for v in request.values()] if reviewer is None
               else reviewer(role, deepcopy(request)))
    require(type(answers) is list and len(answers) == len(request), "incomplete review")
    result = {}
    for answer in answers:
        require(isinstance(answer, dict), "invalid answer")
        t = answer.get("ticker")
        require(isinstance(t, str) and t in request and t not in result
                and answer in request[t]["options"], "unsupported action, reason or reference")
        require(answer["choice"] != "review", "manual evidence review required: " + role + "/" + t)
        result[t] = answer
    log[role] = dict(request=request, response=result)
    return result


def plan_batch(raw, reviewer=None):
    batch = parse(raw)
    s, cfg = batch.sample, batch.cfg
    factors = transform(s, partial=True)
    ranks = screen(factors, cfg["screen"])
    for ticker, values in factors.items():
        ranks[ticker]["missing"] = sorted(k for k, v in values.items() if v is None)
    held = s.account.shares
    findings = {t: evaluate(batch, t, ranks[t]["rank"], factors[t]["volatility"]) for t in held}
    # Preflight runs before any possible paid call. All roles see the legal proposal.
    veto = batch.mode == "final" or batch.signal["state"] == "veto"
    proposal = allocate(batch, ranks, findings)
    # Once a role vetoes a purchase, no replacement or larger purchase can appear.
    ceilings = {t: q for t, q in proposal[1].shares.items() if q > held.get(t, 0)}
    universe = set(held) | set(ceilings)
    log = {}

    def review_stage(role, prior):
        nonlocal proposal
        targets, plan, reasons, _, active = proposal
        book = {}
        for t, rank in ranks.items():
            if role in ROLES[-2:]:
                if t not in universe:
                    continue
            elif t not in universe and rank["rank"] > cfg["exit_rank"] and t != cfg["core"]:
                continue
            fact = batch.evidence[t]
            row = dict(rank, evidence_id=fact["source"], eligibility=fact["status"],
                       research=fact["research"], purchase_gate=gate(batch, ranks, t),
                       trade_date=s.trade_date, as_of=batch.as_of, core=t == cfg["core"],
                       shares=held.get(t, 0), age=s.ages.get(t, 0), price=str(s.prices[t]),
                       sigma20=factors[t]["volatility"], sector=s.sectors[t],
                       checks=findings.get(t), reason=reasons.get(t, "no_entry"),
                       after=plan.shares.get(t, 0), mode=batch.mode, no_buys=veto,
                       night=batch.signal["state"], holdings=len(plan.shares),
                       projected_cash_ratio=str(plan.ratio), minimum=cfg["min_count"],
                       core_range=[str(cfg["core_low"]), str(cfg["core_high"])],
                       min_age=cfg["min_age"], exit_rank=cfg["exit_rank"])
            row.update({name: result[t] for name, result in prior.items()})
            if role in ROLES[-2:]:
                row.update(target=targets.get(t, 0), weight=str(plan.weights.get(t, 0)),
                           min_active_share=active, cash_limit=str(cfg["cash_limit"]))
            book[t] = row
        result = _stage(role, book, reviewer, log)
        for t, answer in result.items():
            if answer["choice"] == "decline":
                del ceilings[t]
        proposal = allocate(batch, ranks, findings, ceilings)
        return result

    bull = review_stage("Bull", {})
    bear = review_stage("Bear", dict(bull=bull))
    manager = review_stage("ResearchManager", dict(bull=bull, bear=bear))
    # A veto may have activated a full-position deferral after the manager review.
    require(allocate(batch, ranks, findings, ceilings) == proposal, "trader drift")
    risk = review_stage("Risk", dict(manager=manager))
    review_stage("FundManager", dict(manager=manager, risk=risk))
    require(allocate(batch, ranks, findings, ceilings) == proposal, "final drift")
    targets, plan, reasons, warnings, active = proposal
    metrics = summary(s, plan)
    rows, unchanged, orders = [], [], []
    for t in sorted(set(held) | set(plan.shares)):
        line = dict(ticker=t, reason=reasons[t], rank=ranks[t]["rank"], age=s.ages.get(t, 0),
                    shares_before=held.get(t, 0), shares_after=plan.shares.get(t, 0),
                    projected_weight=str(plan.weights.get(t, 0)), authority=findings.get(t) or dict(source=batch.evidence[t]["source"],
                        purchase_gate=gate(batch, ranks, t)),
                    review_ref=log["FundManager"]["response"][t]["ref"])
        if plan.actions[t] == "HOLD":
            unchanged.append(line)
        else:
            rows.append(dict(line, decision_id="D-"+t, action=plan.actions[t],
                             target_weight=targets.get(t, 0)))
    for t, side, n in plan.orders:
        orders.append(dict(ticker=t, side=side, shares=n, decision_ref="D-"+t))
    require(plan == audit_plan(s.account, s.prices, rows, [i["ticker"] for i in unchanged],
                               orders, prohibit_buys=veto), "plan mismatch")
    gross = sum((number(s.prices[t]) * n for t, side, n in plan.orders if side == "SELL"), number(0))
    purchases = sum((number(s.prices[t]) * n for t, side, n in plan.orders if side == "BUY"), number(0))
    source = raw if isinstance(raw, bytes) else raw.encode()
    return dict(format="research-plan-v1", policy=cfg["version"], as_of=batch.as_of,
                trade_date=s.trade_date, input_sha256=sha256(source).hexdigest(),
                status="REVIEW_ORDERS" if purchases else "REVIEW_SALES" if orders else "NO_TRADE",
                mode=batch.mode, buy_prohibited=veto,
                rankings=ranks, night=batch.signal, decisions=rows, no_trade_decisions=unchanged,
                orders=orders, metrics=dict(metrics, gross_sales=gross, gross_buys=purchases,
                                             core_weight=plan.weights.get(cfg["core"], 0),
                                             minimum_active_share=active),
                warnings=warnings, roles=log, trace=evidence(log))


def verify_saved(raw, saved):
    doc = decode(saved)
    def recorded(role, request):
        original = doc["roles"][role]
        require(original["request"] == request, "recorded request differs")
        return list(original["response"].values())
    repeated = plan_batch(raw, recorded)
    expected = json.dumps(repeated, default=str, allow_nan=False, sort_keys=True)
    metadata = doc.pop("run")
    require(set(metadata) == {"mode", "model", "usage"} and
            metadata["mode"] in ("offline", "external"), "run metadata")
    if metadata["mode"] == "offline":
        require(metadata["model"] is None and metadata["usage"] == [], "offline metadata")
    else:
        usage = metadata["usage"]
        require(isinstance(metadata["model"], str) and metadata["model"].strip()
                and isinstance(usage, list) and len(usage) == len(ROLES), "incomplete usage")
        for item in usage:
            require(isinstance(item, dict) and
                    item.keys() <= {"prompt_tokens", "completion_tokens", "total_tokens"}
                    and all(type(n) is int and n >= 0 for n in item.values()), "invalid usage")
            if len(item) == 3:
                require(item["prompt_tokens"] + item["completion_tokens"] == item["total_tokens"],
                        "inconsistent usage")
    require(json.dumps(doc, allow_nan=False, sort_keys=True) == expected, "decision drift")
    return True

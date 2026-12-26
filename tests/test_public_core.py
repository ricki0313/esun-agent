"""Run in an empty environment against the installed distribution."""
import unittest
from dataclasses import replace
from decimal import Decimal as D
from quant_agent.agents import validate
from quant_agent.config import settings
from quant_agent.data import synthetic
from quant_agent.execution import Account, execute, encode_quantity, lot_paths
from quant_agent.features import transform
from quant_agent.performance import settled_returns
from quant_agent.pipeline import run
from quant_agent.portfolio import deferrals
from quant_agent.risk import check
from quant_agent.selection import percentiles, screen
from quant_agent.verification import audit_plan


class PublicTests(unittest.TestCase):
    def test_book(self):
        out = run(synthetic())
        self.assertEqual(list(out["roles"]), ["Bull", "Bear", "ResearchManager", "Risk", "FundManager"])
        self.assertEqual(out["orders"], ())
        self.assertEqual(out["reasons"]["8001"], "plan_b")
        self.assertEqual(out["metrics"]["holdings"], 20)
        self.assertEqual(out["metrics"]["estimated_fees"], 0)
        self.assertEqual(out["universe"], 150)
        self.assertEqual(out, run(synthetic()))

    def test_exit(self):
        r = run(synthetic("exit"))
        self.assertEqual(r["metrics"]["holdings"], 20)
        self.assertEqual(r["orders"], (("8001", "SELL", 37000),))
        self.assertEqual(r["metrics"]["estimated_fees"], D("16372.50"))
        self.assertEqual(r["metrics"]["projected_cash"], D("9683627.50"))

    def test_fee_shift(self):
        r = run(synthetic("cap"))
        self.assertEqual(r["orders"], (("8000", "SELL", 11000),))
        self.assertLessEqual(r["core_weight"], D(".24"))
        self.assertGreater(D(24000000) / (D(100000000) - D(4425)), D(".24"))

    def test_lower_bound(self):
        r = run(synthetic("low"))
        self.assertIn("core_below_range_no_buy", r["warnings"])
        self.assertFalse(r["orders"])

    def test_inclusive_boundaries(self):
        for q in (140000, 240000):
            s = synthetic()
            account = Account(s.account.nav, s.account.cash + (200000 - q) * 100,
                              dict(s.account.shares, **{"8000": q}))
            r = run(replace(s, account=account))
            self.assertFalse(r["orders"])
            self.assertNotIn("core_below_range_no_buy", r["warnings"])

    def test_unapproved_subset(self):
        with self.assertRaises(ValueError):
            deferrals({"a", "b"}, 19, 20)
        self.assertEqual(deferrals({"a", "b"}, 19, 20, ["b", "a"]), {"b"})
        with self.assertRaises(ValueError):
            deferrals({"a"}, 18, 20)

    def test_coverage(self):
        s = synthetic()
        role = run(s)["roles"]["Risk"]
        rows = list(role["response"].values())
        for bad in (rows[:-1], rows + rows[:1], [dict(rows[0], code="stale")] + rows[1:],
                    [dict(rows[0], ref=rows[1]["ref"])] + rows[1:]):
            with self.assertRaises(ValueError):
                validate(bad, role["request"], "Risk", settings(s.trade_date))

    def test_buy_and_add(self):
        s = synthetic()
        for t in ("8010", "8099"):
            with self.assertRaisesRegex(ValueError, "buy prohibited"):
                execute(s.account, s.prices, {t: 0.05}, prohibit_buys=True)

    def test_failed_checks(self):
        s = synthetic()
        cfg = settings(s.trade_date)
        ranks = screen(transform(s), cfg["screen"])
        r = run(s)
        with self.assertRaisesRegex(ValueError, "benchmark"):
            check(replace(s, benchmarks={}), ranks, cfg, r["targets"], r["reasons"])
        altered = dict(r["targets"], **{"8002": 0.03})
        with self.assertRaisesRegex(ValueError, "unapproved sale"):
            check(s, ranks, cfg, altered, r["reasons"])

    def test_account_and_inputs(self):
        s = synthetic()
        with self.assertRaises(ValueError):
            Account(D(1), D(0), {"a": 1})
        with self.assertRaises(ValueError):
            transform(replace(s, histories={}))
        with self.assertRaises(ValueError):
            settings("2020-01-01")

    def test_mismatch_rejected(self):
        s = synthetic("exit")
        held = set(s.account.shares) - {"8001"}
        d = [dict(ticker="8001", decision_id="x", action="SELL_ALL", target_weight=0)]
        o = [dict(ticker="8001", side="SELL", shares=37000, decision_ref="x")]
        p = audit_plan(s.account, s.prices, d, held, o, prohibit_buys=True)
        self.assertEqual(p.orders, run(s)["orders"])
        for field, value in (("shares", 36000), ("shares", 0), ("decision_ref", "y"), ("side", "BUY")):
            with self.assertRaises(ValueError):
                audit_plan(s.account, s.prices, d, held, [dict(o[0], **{field: value})], prohibit_buys=True)
        with self.assertRaises(ValueError):
            audit_plan(s.account, s.prices, d, [], o, prohibit_buys=True)

    def test_lots(self):
        for q in range(1000, 21000, 1000):
            w = encode_quantity(q, D("82.55"), D("4982765.31"))
            self.assertEqual(lot_paths(w, D("4982765.31"), "82.55"), (q,) * 3)

    def test_rank(self):
        self.assertEqual(percentiles({"b": 2, "a": 2, "c": None}), {"a": 75, "b": 75, "c": 50})
        self.assertEqual(percentiles({"a": 2, "b": 1}, higher_is_better=False)["a"], 50)

    def test_performance(self):
        self.assertEqual(settled_returns([100, 125, 100]),
                         {"return": D(0), "max_drawdown": D("-.2")})
        with self.assertRaises(ValueError):
            settled_returns([])


if __name__ == "__main__":
    unittest.main()

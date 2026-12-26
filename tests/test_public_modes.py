"""Both trading modes run against one synthetic account and identical market data."""
import json
import unittest
from decimal import Decimal

from quant_agent.importer import example
from quant_agent.planning import plan_batch, verify_saved


def encode(value):
    return json.dumps(value, allow_nan=False, default=str).encode()


def opportunity():
    doc = example("hold")
    account = doc["account"]
    positions = account["positions"]
    market = doc["market"]
    # Make one eligible Top15 name unheld and another underweight.
    if "8010" in positions:
        spare = next(t for t in ("8021", "8022", "8023") if t not in positions)
        positions[spare] = dict(positions.pop("8010"), age=2)
    positions["8009"]["shares"] = 10000
    account["cash"] = str(Decimal(account["nav"]) - sum(
        pos["shares"] * Decimal(market[t]["close"]) for t, pos in positions.items()
    ))
    for t, row in market.items():
        score = .99 if t in ("8009", "8010") else .50
        row["research"] = {"score": score, "mean3": score if t in positions else None}
    return doc


class TradingModeTests(unittest.TestCase):
    def assert_no_purchases(self, doc, plan):
        positions = doc["account"]["positions"]
        self.assertFalse([o for o in plan["orders"] if o["side"] == "BUY"])
        rows = plan["decisions"] + plan["no_trade_decisions"]
        self.assertEqual(len(rows), len(positions))
        self.assertEqual({r["ticker"] for r in rows}, set(positions))
        for row in rows:
            self.assertLessEqual(row["shares_after"], positions[row["ticker"]]["shares"])

    def test_default_allows_both_entry_and_add(self):
        doc = opportunity()
        self.assertEqual(doc["mode"], "normal")
        explicit = plan_batch(encode(doc))
        del doc["mode"]
        plan = plan_batch(encode(doc))
        self.assertFalse(plan["buy_prohibited"])
        self.assertEqual(plan["orders"], explicit["orders"])
        self.assertEqual(plan["policy"], explicit["policy"])
        trades = {r["ticker"]: r for r in plan["decisions"]}
        for ticker, action in (("8010", "BUY"), ("8009", "ADD")):
            row = trades[ticker]
            self.assertEqual(row["action"], action)
            self.assertGreater(row["shares_after"], row["shares_before"])
            size = row["shares_after"] - row["shares_before"]
            self.assertEqual(size % 1000, 0)
            self.assertEqual([o["shares"] for o in plan["orders"]
                              if o["ticker"] == ticker and o["side"] == "BUY"], [size])
        self.assertEqual(trades["8010"]["shares_before"], 0)
        self.assertGreater(trades["8009"]["shares_before"], 0)

    def test_night_veto_and_retention_floor(self):
        doc = opportunity()
        doc["night"].update(latest=-.25, sector=-.01, adr=.01)
        plan = plan_batch(encode(doc))
        self.assertEqual(plan["night"]["state"], "veto")
        self.assert_no_purchases(doc, plan)
        self.assertEqual(plan["metrics"]["holdings"], 20)
        deferred = {r["ticker"] for r in plan["no_trade_decisions"] if r["reason"] == "plan_b"}
        self.assertIn("8001", deferred)

    def test_attention_veto_for_unheld_and_held(self):
        doc = opportunity()
        for ticker in ("8009", "8010"):
            doc["market"][ticker]["evidence"]["status"] = "attention"
        plan = plan_batch(encode(doc))
        self.assertFalse(any(o["ticker"] in ("8009", "8010") and o["side"] == "BUY"
                             for o in plan["orders"]))

    def test_overheat_veto_for_underweight_name(self):
        doc = opportunity()
        history = doc["market"]["8009"]["adjusted"]
        # Move only the MA20 percentile across its boundary. Preserve the execution close.
        for i in range(1, 21):
            history[-1-i] -= .01 * i
        plan = plan_batch(encode(doc))
        self.assertTrue(plan["rankings"]["8009"]["overheated"])
        self.assertFalse(plan["rankings"]["8009"]["high_volatility"])
        self.assertLessEqual(plan["rankings"]["8009"]["rank"], 15)
        self.assertFalse(any(o["ticker"] == "8009" and o["side"] == "BUY"
                             for o in plan["orders"]))

    def test_final_mode_preserves_positions_despite_clear_night(self):
        doc = opportunity()
        doc["mode"] = "final"
        plan = plan_batch(encode(doc))
        self.assertTrue(plan["buy_prohibited"])
        self.assertEqual(plan["night"]["state"], "clear")
        self.assert_no_purchases(doc, plan)
        self.assertEqual(plan["orders"], [])
        self.assertEqual(plan["metrics"]["holdings"], 20)
        self.assertTrue(any(r["ticker"] == "8001" and r["reason"] == "plan_b"
                            for r in plan["no_trade_decisions"]))

    def test_final_core_bounds_and_minimal_repair(self):
        low = example("low", mode="final")
        result = plan_batch(encode(low))
        self.assert_no_purchases(low, result)
        self.assertLess(Decimal(result["metrics"]["core_weight"]), Decimal(".14"))
        self.assertIn("core_below_range_no_buy", result["warnings"])
        high = example("cap", mode="final")
        result = plan_batch(encode(high))
        self.assert_no_purchases(high, result)
        self.assertEqual(len(result["orders"]), 1)
        trim = result["orders"][0]
        self.assertEqual(trim["ticker"], high["core"])
        self.assertEqual(trim["side"], "SELL")
        self.assertGreater(trim["shares"], 0)
        self.assertEqual(trim["shares"] % 1000, 0)
        self.assertLessEqual(Decimal(result["metrics"]["core_weight"]), Decimal(".24"))
        price = Decimal(high["market"][high["core"]]["close"])
        retained = high["account"]["positions"][high["core"]]["shares"] - trim["shares"]
        alternative_fees = (trim["shares"] - 1000) * price * Decimal(".004425")
        alternative_nav = Decimal(high["account"]["nav"]) - alternative_fees
        self.assertGreater((retained + 1000) * price, alternative_nav * Decimal(".24"))

    def test_replay_binds_the_policy(self):
        doc = opportunity()
        source = encode(doc)
        result = plan_batch(source)
        result["run"] = {"mode": "offline", "model": None, "usage": []}
        record = encode(result)
        self.assertTrue(verify_saved(source, record))
        doc["mode"] = "final"
        with self.assertRaises(ValueError):
            verify_saved(encode(doc), record)

    def test_invalid_mode_stops_before_reviews(self):
        doc = opportunity()
        for invalid in ("", "buy", 1, None):
            doc["mode"] = invalid
            with self.subTest(mode=invalid), self.assertRaises(ValueError):
                plan_batch(encode(doc), lambda *_: self.fail("unexpected reviewer call"))

    def test_deferred_sale_cannot_fund_an_add(self):
        for qty, cash in ((77000, "2400000"), (86000, "1500000")):
            doc = example()
            for t, row in doc["market"].items():
                if t != "8009":
                    row["evidence"]["status"] = "attention"
            doc["account"]["positions"]["8021"]["shares"] = 70000
            doc["account"]["positions"]["8019"]["shares"] = qty
            doc["account"]["cash"] = cash
            plan = plan_batch(encode(doc))
            self.assertEqual(plan["orders"], [])
            self.assertEqual(Decimal(plan["metrics"]["projected_cash"]), Decimal(cash))
            self.assertIn("plan_b", [row["reason"] for row in plan["no_trade_decisions"]])

    def test_live_veto_cannot_sell_or_substitute(self):
        doc = opportunity()
        for role_to_veto in ("Bull", "Bear", "ResearchManager", "Risk", "FundManager"):
            def reviewer(role, request):
                answers = []
                for t, row in request.items():
                    choices = row["options"]
                    veto = role == role_to_veto and t in ("8009", "8010")
                    answers.append(next(x for x in choices if x["choice"] == "decline")
                                   if veto else choices[0])
                return answers
            before = plan_batch(encode(doc))
            plan = plan_batch(encode(doc), reviewer)
            self.assertFalse(any(o["ticker"] in ("8009", "8010") for o in plan["orders"]))
            self.assertLessEqual({o["ticker"] for o in plan["orders"]},
                                 {o["ticker"] for o in before["orders"]})
            plan["run"] = {"mode": "external", "model": "test", "usage": [{} for _ in range(5)]}
            self.assertTrue(verify_saved(encode(doc), encode(plan)))

    def test_missing_evidence_or_score_cannot_approve_entry(self):
        for missing in ("score", "eps4", "yoy3"):
            doc = opportunity()
            row = doc["market"]["8010"]
            row["research" if missing == "score" else "evidence"][missing] = None
            plan = plan_batch(encode(doc))
            self.assertNotIn("8010", [item["ticker"] for item in plan["orders"]])

    def test_unknown_night_limits_position_and_never_causes_a_sale(self):
        doc = opportunity()
        doc["night"] = None
        plan = plan_batch(encode(doc))
        self.assertEqual(plan["night"]["state"], "unknown")
        entry = next(x for x in plan["decisions"] if x["ticker"] == "8010")
        self.assertLessEqual(Decimal(entry["projected_weight"]), Decimal("0.025"))

    def test_final_has_no_live_buy_option(self):
        doc = opportunity()
        doc["mode"] = "final"
        for log in plan_batch(encode(doc))["roles"].values():
            for row in log["request"].values():
                self.assertTrue(row["data"]["no_buys"])
                self.assertLessEqual(row["data"]["after"], row["data"]["shares"])
                self.assertFalse({"new_buy", "add"} & {o["choice"] for o in row["options"]})

    def test_other_holding_at_cap_blocks_optional_purchase(self):
        doc = example()
        doc["account"]["positions"]["8001"]["age"] = 1
        doc["account"]["positions"]["8021"]["shares"] = 90000
        doc["account"]["cash"] = "4400000"
        plan = plan_batch(encode(doc))
        self.assertEqual(plan["orders"], [])

    def test_zero_decimal_eps_is_not_a_negative_profit(self):
        for mode in ("normal", "final"):
            doc = example("exit", mode=mode)
            doc["account"]["positions"]["8001"]["age"] = 1
            doc["market"]["8009"]["evidence"].update(
                eps4=[.3, -.2, -.1, 0], yoy3=[-.02] * 3)
            plan = plan_batch(encode(doc))
            self.assertFalse(any(o["ticker"] == "8009" and o["side"] == "SELL"
                                 for o in plan["orders"]))

"""Black-box public input, five-role review and independent replay tests."""
from contextlib import redirect_stderr
from io import StringIO
import json
import sys
import unittest
from unittest.mock import patch

from quant_agent.__main__ import main
from quant_agent.importer import example as sample, parse
from quant_agent.llm import ChatReviewer
from quant_agent.planning import plan_batch, verify_saved, ROLES


def example(case="hold"):
    # This suite pins the original restricted profile. Normal mode has its own suite.
    return sample(case, mode="final")


def encoded(value):
    return json.dumps(value, default=str, allow_nan=False).encode()


class TestPortability(unittest.TestCase):
    def test_market_roundtrip(self):
        for case, count in (("hold", 0), ("exit", 1), ("low", 0), ("cap", 1)):
            doc = example(case)
            raw = encoded(doc)
            plan = plan_batch(raw)
            self.assertEqual(len(plan["rankings"]), 150)
            self.assertEqual(len(plan["orders"]), count)
            self.assertEqual(list(plan["roles"]), list(ROLES))
            self.assertTrue(all(t["side"] == "SELL" for t in plan["orders"]))
            self.assertTrue(all(t["shares_before"] >= t["shares_after"]
                                for t in plan["decisions"] + plan["no_trade_decisions"]))
            plan["run"] = dict(mode="offline", model=None, usage=[])
            self.assertTrue(verify_saved(raw, encoded(plan)))
            plan["metrics"]["gross_sales"] = -1
            with self.assertRaises(ValueError):
                verify_saved(raw, encoded(plan))

    def test_fake_transport_and_recording(self):
        def respond(url, key, body):
            payload = json.loads(body)
            entries = json.loads(payload["messages"][-1]["content"])
            answer = {"rows": [r["options"][0] for r in entries.values()]}
            return encoded(dict(choices=[dict(finish_reason="stop",
                                                message=dict(content=json.dumps(answer)))],
                                usage=dict(total_tokens=3, prompt_tokens=1, completion_tokens=2)))
        raw = encoded(example())
        model = ChatReviewer("https://example.invalid/chat", "fake", sender=respond)
        with patch.dict("os.environ", {"QUANT_AGENT_TOKEN": "dummy"}):
            plan = plan_batch(raw, model)
        self.assertEqual(model.calls, list(ROLES))
        plan["run"] = dict(mode="external", model=model.model, usage=model.usage)
        self.assertTrue(verify_saved(raw, encoded(plan)))
        plan["run"]["usage"].pop()
        with self.assertRaises(ValueError):
            verify_saved(raw, encoded(plan))

    def test_evidence_mismatch(self):
        for mode in ("review", "badref", "missing", "duplicate", "new_buy", "badcode"):
            invoked = []
            def tamper(role, request):
                invoked.append(role)
                rows = [v["options"][int(mode == "review")] for v in request.values()]
                if mode == "missing":
                    rows.pop()
                if mode == "duplicate":
                    rows[0] = rows[1]
                if mode == "badref":
                    rows[0]["ref"] = "unknown"
                if mode == "badcode":
                    rows[0]["code"] = "trim"
                if mode == "new_buy":
                    rows[0]["choice"] = mode
                return rows
            with self.assertRaises(ValueError):
                plan_batch(encoded(example()), tamper)
            self.assertEqual(invoked, ["Bull"])

    def test_preflight_before_review(self):
        for key in ("bad_date", "bad_cash", "halt", "basket", "quantity", "negative", "event"):
            doc = example()
            if key == "bad_date":
                doc["as_of"] = doc["trade_date"]
            if key == "bad_cash":
                doc["account"]["cash"] = "0"
            if key == "halt":
                doc["market"]["8000"]["evidence"]["status"] = "halt"
            if key == "basket":
                doc["benchmarks"].popitem()
            if key == "quantity":
                doc["account"]["positions"]["8000"]["shares"] = -100
            if key == "negative":
                doc["market"]["8000"]["adjusted"][-1] = -1
            if key == "event":
                doc["market"]["8000"]["evidence"]["company_event"] = True
            with self.assertRaises(ValueError, msg=key):
                plan_batch(encoded(doc), lambda *_: self.fail("unexpected call"))

    def test_cli_never_implicitly_shares(self):
        for args in (["--input", "absent.json", "--live-review"],
                     ["--input", "absent.json", "--share-inputs"]):
            with patch.object(sys, "argv", ["agent"]+args), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit):
                    main()

    def test_incomplete_data(self):
        doc = example()
        doc["night"] = None
        doc["market"]["8000"]["adjusted"][0] = None
        plan = plan_batch(encoded(doc))
        self.assertEqual(plan["night"]["state"], "unknown")
        self.assertIn("distance_high", plan["rankings"]["8000"]["missing"])
        self.assertIsNone(plan["no_trade_decisions"][0]["authority"]["exceptions"]["stop_loss"])
        doc["market"]["8000"]["adjusted"][-2] = None
        with self.assertRaises(ValueError):
            parse(encoded(doc))

    def test_evidence_and_count(self):
        for kind in ("stop_loss", "landmine"):
            doc = example("exit")
            pos = doc["account"]["positions"]["8001"]
            pos["age"] = 2
            plan = plan_batch(encoded(doc))
            self.assertFalse(plan["orders"])
            if kind == "stop_loss":
                pos["verified_cost"] = "200"
            else:
                facts = doc["market"]["8001"]["evidence"]
                facts.update(eps4=[-1]*4, yoy3=[-1]*3)
            plan = plan_batch(encoded(doc))
            self.assertEqual(plan["decisions"][0]["reason"], kind)
            del doc["account"]["positions"]["8020"]
            doc["account"]["cash"] = str(int(doc["account"]["cash"]) + 3700000)
            with self.assertRaisesRegex(ValueError, "too few"):
                plan_batch(encoded(doc))

    def test_guard_after_changing_information(self):
        doc = example()
        plan = plan_batch(encoded(doc))
        self.assertEqual([t["ticker"] for t in plan["no_trade_decisions"]
                          if t["reason"] == "plan_b"], ["8001"])
        plan["run"] = dict(mode="offline", model=None, usage=[])
        doc["as_of"] = "2030-01-31"
        with self.assertRaises(ValueError):
            verify_saved(encoded(doc), encoded(plan))

"""Synthetic scenario contracts. No remote requests in this suite."""
import json
import unittest
from unittest.mock import patch

from quant_agent.llm import ChatReviewer, decode
from quant_agent.rotation import market_signal, simulate


def custom(stage=None, name=None, choice=None):
    def select(role, request):
        def pick(ticker, item):
            if role == stage and (name is None or name == ticker):
                for row in item["options"]:
                    if row["choice"] == choice:
                        return row
            return item["options"][0]
        return [pick(t, item) for t, item in request.items()]
    return select


class RotationTests(unittest.TestCase):
    def test_primary_and_reserve(self):
        result = simulate()
        self.assertEqual(result["orders"], (("8001", "SELL", 37000),
                                            ("8010", "BUY", 30000), ("8020", "BUY", 25000)))
        self.assertEqual(result["metrics"]["holdings"], 21)
        self.assertEqual(result["metrics"]["estimated_fees"], 24210)
        self.assertEqual(result["reasons"]["8020"], "reserve")
        self.assertEqual(result["reasons"]["8040"], "retain")
        self.assertEqual(list(result["roles"]), ["Bull", "Bear", "ResearchManager", "Risk", "FundManager"])
        self.assertEqual(result, simulate())

    def test_known_and_missing_signals(self):
        period = [.01, -.01] * 10
        veto = market_signal(period, -.04, .03, -.01)
        missing = market_signal(period[:-1], -.04, .03, -.01)
        self.assertEqual(veto["state"], "veto")
        self.assertEqual(missing["state"], "unknown")
        self.assertEqual(market_signal(period, -.04, .03, .01)["state"], "clear")
        self.assertEqual(market_signal(period, veto["threshold"], -.02, .02)["state"], "clear")
        for signal in (veto, missing):
            result = simulate(signal=signal)
            self.assertFalse(result["orders"])
            self.assertEqual(result["reasons"]["8001"], "plan_b")
            self.assertEqual(len(result["shares"]), 20)

    def test_every_review_can_affect_entries(self):
        for stage, choice in (("Bull", "pass"), ("Bear", "pass"),
                              ("ResearchManager", "exclude"), ("Risk", "deny"),
                              ("FundManager", "exclude")):
            with self.subTest(stage=stage):
                result = simulate(reviewer=custom(stage, "8010", choice))
                self.assertNotIn("8010", result["shares"])
                self.assertIn("8021", result["shares"])
                self.assertEqual(len(result["shares"]), 21)

    def test_manager_downsize_is_not_sale(self):
        result = simulate(reviewer=custom("FundManager", "8020", "half"))
        self.assertIn(("8020", "BUY", 12000), result["orders"])
        self.assertEqual(sum(side == "SELL" for _, side, _ in result["orders"]), 1)

    def test_all_vetoes_recompute_retention(self):
        for stage, choice in (("Risk", "deny"), ("FundManager", "exclude")):
            result = simulate(reviewer=custom(stage, None, choice))
            self.assertEqual(result["metrics"]["holdings"], 20)
            self.assertEqual(result["orders"], ())

    def test_untrusted_responses(self):
        for kind in ("missing", "duplicate", "ref", "choice", "code", "extra"):
            calls = []

            def corrupt(stage, request):
                calls.append(stage)
                rows = custom()(stage, request)
                if kind == "missing":
                    return rows[:-1]
                if kind == "duplicate":
                    rows[0] = rows[1]
                else:
                    rows[0][kind] = "bad"
                return rows

            with self.assertRaises(ValueError):
                simulate(reviewer=corrupt)
            self.assertEqual(calls, ["Bull"])


    def test_serialized_replay(self):
        from quant_agent.replay import replay_rotation

        for experiment in (simulate(), simulate(reviewer=custom("Risk", "8010", "deny"))):
            record = json.loads(json.dumps(experiment, default=str))
            self.assertEqual(replay_rotation(record)["orders"], experiment["orders"])
            record["metrics"]["projected_cash"] = "0"
            with self.assertRaisesRegex(ValueError, "portfolio drift"):
                replay_rotation(record)

    def test_replay_rejects_changed_input(self):
        from quant_agent.replay import replay_rotation

        record = simulate()
        record["roles"]["Risk"]["request"]["8010"]["data"]["price"] = 1
        with self.assertRaisesRegex(ValueError, "request drift"):
            replay_rotation(record)

    def test_concentration_checks(self):
        from dataclasses import replace
        from quant_agent.data import synthetic
        from quant_agent.pipeline import run

        sample = synthetic()
        with self.assertRaisesRegex(ValueError, "sector cap"):
            run(replace(sample, sectors=dict.fromkeys(sample.sectors, "same")))


class TransportTests(unittest.TestCase):
    def test_configuration(self):
        for address in ("http://invalid.example/path", "https://me@invalid.example/path",
                        "https://invalid.example/path?key=dummy", "https://invalid.example"):
            with self.assertRaises(ValueError):
                ChatReviewer(address, "mock")

    def test_no_token(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(RuntimeError):
                simulate(reviewer=ChatReviewer("https://invalid.example/chat", "mock"))

    @patch.dict("os.environ", {"QUANT_AGENT_TOKEN": "synthetic"})
    def test_injected_transport(self):
        def sender(url, key, body):
            payload = json.loads(body)
            request = json.loads(payload["messages"][1]["content"])
            response = json.dumps({"rows": custom()("", request)})
            return json.dumps(dict(choices=[dict(finish_reason="stop", message={"content": response})],
                                   usage=dict(total_tokens=4)))

        reviewer = ChatReviewer("https://invalid.example/chat", "mock", sender=sender)
        self.assertEqual(simulate(reviewer=reviewer)["orders"], simulate()["orders"])
        self.assertEqual(len(reviewer.calls), 5)
        self.assertEqual(len(reviewer.usage), 5)
        with self.assertRaises(RuntimeError):
            simulate(reviewer=reviewer)

    @patch.dict("os.environ", {"QUANT_AGENT_TOKEN": "synthetic"})
    def test_stop_on_truncation(self):
        r = ChatReviewer("https://invalid.example/chat", "mock",
                         sender=lambda *_: '{"choices":[{"finish_reason":"length"}]}')
        with self.assertRaises(RuntimeError):
            simulate(reviewer=r)
        self.assertEqual(r.calls, ["Bull"])

    def test_bad_json(self):
        for s in ('{"k":1,"k":2}', '{"k":NaN}', "invalid"):
            with self.assertRaises(ValueError):
                decode(s)


if __name__ == "__main__":
    unittest.main()

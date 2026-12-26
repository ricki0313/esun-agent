"""Verify the order formula, direction, and whole-lot constraint."""

import unittest

from src.order_calculator import calculate_order


class TestOrderCalculator(unittest.TestCase):
    def test_buy_sell_and_no_order(self):
        for holdings, shares, action in (
            (1000, 3000, "BUY"),
            (6000, -2000, "SELL"),
            (4000, 0, None),
        ):
            with self.subTest(holdings=holdings):
                self.assertEqual(
                    calculate_order(0.04, 10_000_000, 100, holdings),
                    {"target_shares": 4000, "order_shares": shares, "action": action},
                )

    def test_rounds_down_to_whole_lots(self):
        for nav, expected in (
            (99_999, 0),
            (100_000, 1000),
            (199_999, 1000),
            (200_000, 2000),
        ):
            with self.subTest(nav=nav):
                result = calculate_order(1, nav, 100, 0)
                self.assertEqual(result["target_shares"], expected)
                self.assertEqual(result["order_shares"], expected)
                self.assertEqual(result["action"], "BUY" if expected else None)

    def test_uses_weight_nav_and_previous_close(self):
        self.assertEqual(
            calculate_order(0.04, 10_000_000, 150, 1000),
            {"target_shares": 2000, "order_shares": 1000, "action": "BUY"},
        )

    def test_zero_target_liquidates_holdings(self):
        for weight, nav in ((0, 10_000_000), (0.04, 0)):
            with self.subTest(weight=weight, nav=nav):
                self.assertEqual(
                    calculate_order(weight, nav, 100, 3000),
                    {"target_shares": 0, "order_shares": -3000, "action": "SELL"},
                )

    def test_all_order_quantities_are_integer_lots(self):
        for close in (33.3, 100, 150, 500):
            for holdings in (0, 1000, 5000):
                with self.subTest(close=close, holdings=holdings):
                    result = calculate_order(0.04, 10_000_000, close, holdings)
                    self.assertIsInstance(result["order_shares"], int)
                    self.assertEqual(result["order_shares"] % 1000, 0)
                    self.assertEqual(
                        result["order_shares"], result["target_shares"] - holdings
                    )

    def test_rejects_invalid_holdings(self):
        for holdings in (1, 999, 1500, -1000, 1000.5, True):
            with self.subTest(holdings=holdings), self.assertRaises(ValueError):
                calculate_order(0.04, 10_000_000, 100, holdings)

    def test_rejects_invalid_numeric_inputs(self):
        valid = {"target_weight": 0.04, "previous_nav": 10_000_000, "previous_close": 100}
        for name in valid:
            for value in (-1, float("nan"), float("inf"), float("-inf"), True):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    calculate_order(**{**valid, name: value}, current_shares=0)
        with self.assertRaises(ValueError):
            calculate_order(0.04, 10_000_000, 0, 0)


if __name__ == "__main__":
    unittest.main()

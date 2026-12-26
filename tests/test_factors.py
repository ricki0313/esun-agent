"""Unit tests with synthetic prices and independently computed expectations."""

import math
import statistics
import unittest

import pandas as pd

from src.factors import calculate_factors


class TestFactors(unittest.TestCase):
    @staticmethod
    def prices(closes, ticker="0050"):
        return pd.DataFrame({
            "ticker": ticker,
            "date": pd.bdate_range("2025-01-01", periods=len(closes)),
            "close": closes,
        })

    def test_formulas_use_latest_price_and_exact_lags(self):
        # Latest 161, 20 sessions ago 141, 60 sessions ago 101.
        result = calculate_factors(self.prices(range(100, 162))).iloc[0]
        self.assertEqual(result["ticker"], "0050")
        self.assertAlmostEqual(result["momentum_20d"], 161 / 141 - 1)
        self.assertAlmostEqual(result["momentum_60d"], 161 / 101 - 1)
        expected_returns = [current / (current - 1) - 1 for current in range(142, 162)]
        self.assertAlmostEqual(result["volatility_20d"], statistics.stdev(expected_returns))

    def test_unsorted_multiple_stocks_and_input_unchanged(self):
        frame = pd.concat([
            self.prices([100] * 61, "2330"),
            self.prices([100 * 1.01 ** i for i in range(61)]),
        ], ignore_index=True).sample(frac=1, random_state=7)
        frame["date"] = frame["date"].dt.strftime("%Y-%m-%d")
        original = frame.copy(deep=True)
        result = calculate_factors(frame).set_index("ticker")
        self.assertEqual(set(result.index), {"2330", "0050"})
        self.assertEqual(len(result), 2)
        for column in result.columns:
            self.assertAlmostEqual(result.loc["2330", column], 0)
        self.assertAlmostEqual(result.loc["0050", "momentum_20d"], 1.01 ** 20 - 1)
        self.assertAlmostEqual(result.loc["0050", "momentum_60d"], 1.01 ** 60 - 1)
        self.assertAlmostEqual(result.loc["0050", "volatility_20d"], 0)
        pd.testing.assert_frame_equal(frame, original)

    def test_history_boundaries(self):
        for length in (1, 20, 21, 60, 61):
            with self.subTest(length=length):
                row = calculate_factors(self.prices([100] * length)).iloc[0]
                for column, minimum in (("momentum_20d", 21),
                                        ("momentum_60d", 61),
                                        ("volatility_20d", 21)):
                    if length < minimum:
                        self.assertTrue(math.isnan(row[column]))
                    else:
                        self.assertEqual(row[column], 0)

    def test_volatility_only_uses_latest_twenty_returns(self):
        closes = [10, 100] + [100] * 20
        result = calculate_factors(self.prices(closes)).iloc[0]
        self.assertEqual(result["volatility_20d"], 0)

    def test_empty_input(self):
        result = calculate_factors(pd.DataFrame(columns=["ticker", "date", "close"]))
        self.assertTrue(result.empty)
        self.assertEqual(list(result.columns), [
            "ticker", "momentum_20d", "momentum_60d", "volatility_20d",
        ])

    def test_missing_columns(self):
        for column in ("ticker", "date", "close"):
            with self.subTest(column=column), self.assertRaises(ValueError):
                calculate_factors(self.prices([100]).drop(columns=column))

    def test_duplicate_stock_dates(self):
        frame = self.prices([100])
        with self.assertRaises(ValueError):
            calculate_factors(pd.concat([frame, frame], ignore_index=True))

    def test_invalid_values(self):
        for column, values in {
            "ticker": [None],
            "date": [None, "not-a-date", "NaT"],
            "close": [None, 0, -1, float("inf"), float("-inf"), "invalid"],
        }.items():
            for value in values:
                with self.subTest(column=column, value=value):
                    frame = self.prices([100])
                    frame[column] = value
                    with self.assertRaises(ValueError):
                        calculate_factors(frame)


if __name__ == "__main__":
    unittest.main()

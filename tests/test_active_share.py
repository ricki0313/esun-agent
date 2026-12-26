"""Synthetic mock/fixture weights only, never official ETF holdings."""

from copy import deepcopy
import unittest

from src.active_share import calculate_active_share, check_active_share


class TestCalculateActiveShare(unittest.TestCase):
    def test_identical_portfolios_have_zero_active_share(self):
        fixture_weights = {"MOCK_A": 0.6, "MOCK_B": 0.4}
        self.assertEqual(calculate_active_share(fixture_weights, fixture_weights.copy()), 0.0)

    def test_disjoint_fully_invested_portfolios_have_active_share_one(self):
        self.assertEqual(
            calculate_active_share({"MOCK_A": 0.6, "MOCK_B": 0.4}, {"MOCK_C": 1.0}),
            1.0,
        )

    def test_partial_overlap(self):
        fixture_portfolio = {"MOCK_A": 0.5, "MOCK_B": 0.3, "MOCK_C": 0.2}
        fixture_benchmark = {"MOCK_A": 0.3, "MOCK_B": 0.4, "MOCK_D": 0.3}
        self.assertEqual(calculate_active_share(fixture_portfolio, fixture_benchmark), 0.4)

    def test_benchmark_only_ticker_has_zero_portfolio_weight(self):
        self.assertEqual(
            calculate_active_share({"MOCK_A": 0.5}, {"MOCK_A": 0.5, "MOCK_B": 0.2}),
            0.1,
        )

    def test_portfolio_only_ticker_has_zero_benchmark_weight(self):
        self.assertEqual(
            calculate_active_share({"MOCK_A": 0.5, "MOCK_B": 0.2}, {"MOCK_A": 0.5}),
            0.1,
        )

    def test_partial_weights_are_not_normalized_or_given_implied_cash(self):
        self.assertEqual(calculate_active_share({"MOCK_A": 0.95}, {"MOCK_A": 1.0}), 0.025)

    def test_empty_weight_mappings_follow_the_formula(self):
        self.assertEqual(calculate_active_share({}, {}), 0.0)
        self.assertEqual(calculate_active_share({}, {"MOCK_A": 1.0}), 0.5)
        self.assertEqual(calculate_active_share({"MOCK_A": 1.0}, {}), 0.5)

    def test_calculation_is_symmetric_and_within_range(self):
        fixture_portfolio = {"MOCK_A": 0.2, "MOCK_B": 0.75}
        fixture_benchmark = {"MOCK_A": 0.5, "MOCK_C": 0.5}
        result = calculate_active_share(fixture_portfolio, fixture_benchmark)
        self.assertIsInstance(result, float)
        self.assertGreaterEqual(result, 0)
        self.assertLessEqual(result, 1)
        self.assertEqual(result, calculate_active_share(fixture_benchmark, fixture_portfolio))

    def test_invalid_weights_raise_in_either_mapping(self):
        for weight in (-0.1, 1.1, float("nan"), float("inf"), None, "0.2", True):
            for invalid_side in (0, 1):
                with self.subTest(weight=weight, side=invalid_side):
                    fixture_inputs = [{"MOCK_A": 0.5}, {"MOCK_A": 0.5}]
                    fixture_inputs[invalid_side] = {"MOCK_A": weight}
                    with self.assertRaisesRegex(ValueError, "finite weight"):
                        calculate_active_share(*fixture_inputs)

    def test_total_weight_above_one_is_rejected(self):
        for fixture_inputs in (
            ({"MOCK_A": 0.6, "MOCK_B": 0.6}, {}),
            ({}, {"MOCK_A": 0.6, "MOCK_B": 0.6}),
        ):
            with self.subTest(inputs=fixture_inputs), self.assertRaisesRegex(ValueError, "total weight"):
                calculate_active_share(*fixture_inputs)


class TestCheckActiveShare(unittest.TestCase):
    def test_each_mock_etf_has_its_own_result(self):
        fixture_portfolio = {"MOCK_A": 0.6, "MOCK_B": 0.4}
        fixture_benchmarks = {
            "MOCK_ETF_SAME": {"MOCK_A": 0.6, "MOCK_B": 0.4},
            "MOCK_ETF_DIFFERENT": {"MOCK_C": 1.0},
        }
        self.assertEqual(check_active_share(fixture_portfolio, fixture_benchmarks), {
            "MOCK_ETF_SAME": {"active_share": 0.0, "below_threshold": True},
            "MOCK_ETF_DIFFERENT": {"active_share": 1.0, "below_threshold": False},
        })

    def test_fifteen_percent_boundary_is_strict(self):
        fixture_benchmarks = {"MOCK_ETF": {"MOCK_A": 0.4, "MOCK_B": 0.6}}
        for weight_a, weight_b, expected_share, expected_flag in (
            (0.5499, 0.4501, 0.1499, True),
            (0.55, 0.45, 0.15, False),
            (0.5501, 0.4499, 0.1501, False),
            (0.57, 0.43, 0.17, False),
        ):
            with self.subTest(active_share=expected_share):
                fixture_portfolio = {"MOCK_A": weight_a, "MOCK_B": weight_b}
                result = check_active_share(fixture_portfolio, fixture_benchmarks)["MOCK_ETF"]
                self.assertEqual(result["active_share"], expected_share)
                self.assertIs(result["below_threshold"], expected_flag)

    def test_custom_threshold(self):
        fixture_portfolio = {"MOCK_A": 0.6, "MOCK_B": 0.4}
        fixture_benchmarks = {"MOCK_ETF": {"MOCK_A": 0.4, "MOCK_B": 0.6}}
        for threshold, expected_flag in ((0, False), (0.2, False), (0.25, True), (1, True)):
            with self.subTest(threshold=threshold):
                result = check_active_share(fixture_portfolio, fixture_benchmarks, threshold)
                self.assertIs(result["MOCK_ETF"]["below_threshold"], expected_flag)

    def test_empty_benchmarks_returns_no_results(self):
        self.assertEqual(check_active_share({"MOCK_A": 0.95}, {}), {})

    def test_inputs_are_unchanged_and_calls_are_independent(self):
        fixture_portfolio = {"MOCK_A": 0.6, "MOCK_B": 0.4}
        fixture_benchmarks = {"MOCK_ETF": {"MOCK_A": 0.6, "MOCK_B": 0.4}}
        original = deepcopy((fixture_portfolio, fixture_benchmarks))
        result = check_active_share(fixture_portfolio, fixture_benchmarks)
        self.assertEqual(result, check_active_share(fixture_portfolio, fixture_benchmarks))
        self.assertEqual((fixture_portfolio, fixture_benchmarks), original)
        result["MOCK_ETF"]["active_share"] = 1.0
        self.assertEqual(
            check_active_share(fixture_portfolio, fixture_benchmarks)["MOCK_ETF"]["active_share"],
            0.0,
        )

    def test_invalid_threshold_is_rejected(self):
        for threshold in (-0.1, 1.1, float("nan"), float("inf"), None, "0.2", True):
            with self.subTest(threshold=threshold), self.assertRaisesRegex(ValueError, "threshold"):
                check_active_share({}, {}, threshold)

    def test_invalid_benchmark_error_identifies_mock_etf(self):
        with self.assertRaisesRegex(ValueError, "MOCK_ETF_BAD"):
            check_active_share({}, {"MOCK_ETF_BAD": {"MOCK_A": -0.1}})


if __name__ == "__main__":
    unittest.main()

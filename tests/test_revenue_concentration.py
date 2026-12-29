import unittest
from pathlib import Path

import pandas as pd

from notebooks.revenue_concentration import minimum_covering_count


class RevenueConcentrationTest(unittest.TestCase):
    def test_include_product_crossing_target(self):
        self.assertEqual(minimum_covering_count(pd.Series([0.6, 0.85, 1.0])), 2)

    def test_exact_threshold_does_not_include_next_product(self):
        self.assertEqual(minimum_covering_count(pd.Series([0.8, 0.9, 1.0])), 1)

    def test_largest_product_alone_reaches_target(self):
        self.assertEqual(minimum_covering_count(pd.Series([0.9, 1.0])), 1)

    def test_final_product_can_be_required(self):
        self.assertEqual(minimum_covering_count(pd.Series([0.5, 1.0])), 2)

    def test_invalid_or_unreachable_threshold(self):
        for shares, target in (([], 0.8), ([0.5], 0.8), ([1.0], 0),
                               ([1.0], 1.1), ([1.0], float("nan")),
                               ([0.9, 0.8], 0.8), ([float("nan"), 1.0], 0.8)):
            with self.subTest(shares=shares, target=target):
                with self.assertRaises(ValueError):
                    minimum_covering_count(pd.Series(shares, dtype=float), target)

    def test_included_snapshot_reaches_eighty_percent_with_993_products(self):
        snapshot = Path(__file__).resolve().parents[1] / "data" / "clean_retail.csv"
        sales = pd.read_csv(snapshot, usecols=["Description", "Revenue"])
        ranked = sales.groupby("Description")["Revenue"].sum().sort_values(ascending=False)
        cumulative = (ranked / ranked.sum()).cumsum()
        count = minimum_covering_count(cumulative)
        self.assertEqual(len(ranked), 4444)
        self.assertEqual(count, 993)
        self.assertLess(cumulative.iloc[count - 2], 0.8)
        self.assertGreaterEqual(cumulative.iloc[count - 1], 0.8)

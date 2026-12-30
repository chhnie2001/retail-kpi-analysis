import unittest
from pathlib import Path

import pandas as pd

from notebooks.cohort_retention import complete_observed_cohorts


def pivot(sales):
    months = pd.to_datetime(sales["InvoiceDate"]).dt.to_period("M")
    first = months.groupby(sales["Customer ID"]).transform("min")
    age = (months.dt.year - first.dt.year) * 12 + months.dt.month - first.dt.month + 1
    return (
        sales.assign(CohortMonth=first, CohortIndex=age)
        .groupby(["CohortMonth", "CohortIndex"])["Customer ID"].nunique().unstack()
    ), months.max()


class CohortRetentionTest(unittest.TestCase):
    def test_observed_zero_is_distinct_from_future(self):
        sales = pd.DataFrame({
            "Customer ID": ["A", "B", "B", "B", "C"],
            "InvoiceDate": ["2010-01-01", "2010-01-15", "2010-03-01",
                            "2010-03-01", "2010-02-01"],
        })
        counts, end = pivot(sales)
        table = complete_observed_cohorts(counts, end)
        jan, feb = pd.Period("2010-01"), pd.Period("2010-02")
        self.assertEqual(list(table.columns), [1, 2, 3])
        self.assertEqual(table.loc[jan, 1], 2)
        self.assertEqual(table.loc[jan, 2], 0)
        self.assertEqual(table.loc[jan, 3], 1)
        self.assertEqual(table.loc[feb, 2], 0)
        self.assertTrue(pd.isna(table.loc[feb, 3]))
        rates = table.div(table[1], axis=0)
        self.assertEqual(rates.loc[jan, 2], 0)
        self.assertEqual(rates.loc[jan, 3], 0.5)

    def test_month_with_no_purchases_by_any_customer(self):
        sales = pd.DataFrame({"Customer ID": ["A", "A"],
                              "InvoiceDate": ["2010-01-01", "2010-03-01"]})
        counts, end = pivot(sales)
        self.assertNotIn(2, counts.columns)
        table = complete_observed_cohorts(counts, end)
        self.assertEqual(table.iloc[0].tolist(), [1, 0, 1])

    def test_one_month_and_input_unchanged(self):
        counts = pd.DataFrame({1: [2]}, index=pd.PeriodIndex(["2010-01"], freq="M"))
        before = counts.copy()
        result = complete_observed_cohorts(counts, "2010-01")
        self.assertEqual(result.iloc[0, 0], 2)
        pd.testing.assert_frame_equal(counts, before)

    def test_invalid_cohort_sizes_or_window(self):
        index = pd.PeriodIndex(["2010-01"], freq="M")
        for counts, end in [
            (pd.DataFrame(), "2010-01"),
            (pd.DataFrame({1: [0]}, index=index), "2010-01"),
            (pd.DataFrame({1: [1]}, index=index), "2009-12"),
        ]:
            with self.subTest(counts=counts, end=end), self.assertRaises(ValueError):
                complete_observed_cohorts(counts, end)

    def test_included_snapshot_preserves_counts_and_censors_future(self):
        snapshot = Path(__file__).resolve().parents[1] / "data" / "clean_retail.csv"
        sales = pd.read_csv(snapshot, usecols=["Customer ID", "InvoiceDate"])
        counts, end = pivot(sales)
        result = complete_observed_cohorts(counts, end)
        self.assertEqual(str(end), "2010-12")
        self.assertEqual(pd.to_datetime(sales.InvoiceDate).max().day, 9)
        self.assertEqual(result.shape, (13, 13))
        pd.testing.assert_frame_equal(result, counts)
        self.assertEqual(result.notna().sum().sum(), 91)
        self.assertEqual(result.isna().sum().sum(), 78)


if __name__ == "__main__":
    unittest.main()

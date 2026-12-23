import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from notebooks.retail_cleaning import SOURCE_COLUMNS, SOURCE_SHEET, clean_sales, write_sales


SCRIPT = Path(__file__).resolve().parents[1] / "notebooks" / "retail_cleaning.py"


def lines():
    return pd.DataFrame([
        [123, "P1", "Item", 3, "2009-12-01", 2.5, 1001.0, "UK"],
        ["C124", "P2", "Cancelled", 2, "2009-12-01", 5.0, 1001.0, "UK"],
        [125, "P3", "Unknown customer", 3, "2009-12-01", 2.0, None, "UK"],
        [126, "P4", "Return", -1, "2009-12-01", 3.0, 1002.0, "UK"],
        [127, "P5", "Free", 2, "2009-12-01", 0.0, 1002.0, "UK"],
        [128, "P6", "Zero units", 0, "2009-12-01", 1.0, 1003.0, "UK"],
        [129, "P7", "Negative price", 1, "2009-12-01", -1.0, 1003.0, "UK"],
        [130, "P8", None, 1, "2009-12-02", 0.5, 1004.0, "UK"],
    ], columns=SOURCE_COLUMNS)


class RetailCleaningTest(unittest.TestCase):
    def run_cli(self, workbook, output):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--input", str(workbook), "--output", str(output)],
            cwd=workbook.parent, capture_output=True, text=True, check=False,
        )

    def test_filter_rules_revenue_row_order_and_input_unchanged(self):
        raw = lines()
        sales = clean_sales(raw)
        self.assertEqual(sales["Invoice"].tolist(), [123, 130])
        self.assertEqual(sales["Revenue"].tolist(), [7.5, 0.5])
        self.assertEqual(tuple(sales.columns), (*SOURCE_COLUMNS, "Revenue"))
        self.assertTrue(pd.isna(sales.iloc[1]["Description"]))
        pd.testing.assert_frame_equal(raw, lines())

    def test_missing_required_columns(self):
        with self.assertRaisesRegex(ValueError, "Missing required columns: Price, Customer ID"):
            clean_sales(lines().drop(columns=["Price", "Customer ID"]))

    def test_all_excluded_still_keeps_output_schema(self):
        sales = clean_sales(lines().iloc[1:7])
        self.assertTrue(sales.empty)
        self.assertEqual(tuple(sales.columns), (*SOURCE_COLUMNS, "Revenue"))

    def test_cli_uses_named_sheet_and_csv_has_no_index(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            workbook, output = path / "input.xlsx", path / "output.csv"
            with pd.ExcelWriter(workbook, engine="openpyxl") as writer:
                lines().iloc[:0].to_excel(writer, index=False, sheet_name="Year 2010-2011")
                lines().to_excel(writer, index=False, sheet_name=SOURCE_SHEET)
            result = self.run_cli(workbook, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("8 raw rows -> 2 sales rows", result.stdout)
            csv = pd.read_csv(output)
            self.assertEqual(tuple(csv.columns), (*SOURCE_COLUMNS, "Revenue"))
            self.assertEqual(csv["Invoice"].tolist(), [123, 130])
            self.assertEqual(csv["Revenue"].tolist(), [7.5, 0.5])

    def test_missing_quantity_or_price_is_still_filtered(self):
        raw = lines().iloc[[0, 7]].copy()
        for column in ("Quantity", "Price"):
            with self.subTest(column=column):
                incomplete = raw.copy()
                incomplete.loc[7, column] = None
                self.assertEqual(clean_sales(incomplete)["Invoice"].tolist(), [123])

    def test_invalid_amount_in_workbook_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            workbook, output = path / "input.xlsx", path / "output.csv"
            for column, value, error in (
                ("Price", "inf", "Price contains an infinite value"),
                ("Quantity", "-inf", "Quantity contains an infinite value"),
                ("Price", "wrong", "Price contains a nonnumeric value"),
            ):
                with self.subTest(column=column, value=value):
                    raw = lines().iloc[:1].copy()
                    raw[column] = value
                    raw.to_excel(workbook, index=False, sheet_name=SOURCE_SHEET)
                    output.write_text("previous contents\n")
                    result = self.run_cli(workbook, output)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(error, result.stderr)
                    self.assertEqual(output.read_text(), "previous contents\n")
                    self.assertCountEqual(path.iterdir(), [workbook, output])

    def test_floating_point_revenue_overflow_is_rejected(self):
        raw = lines().iloc[:1].copy()
        raw["Quantity"] = 10
        raw["Price"] = 1e308
        with self.assertRaisesRegex(ValueError, "Revenue overflow"):
            clean_sales(raw)

    def test_integer_revenue_overflow_preserves_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            workbook, output = path / "input.xlsx", path / "output.csv"
            # These representable input integers wrap to a negative or a positive
            # int64 product; neither may overwrite the previous report.
            for quantity, price in ((4_000_000_000, 3_000_000_000),
                                    (4_000_000_000, 5_000_000_000)):
                with self.subTest(quantity=quantity, price=price):
                    raw = lines().iloc[:1].copy()
                    raw["Quantity"], raw["Price"] = quantity, price
                    raw.to_excel(workbook, index=False, sheet_name=SOURCE_SHEET)
                    output.write_text("previous contents\n")
                    result = self.run_cli(workbook, output)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Revenue overflow", result.stderr)
                    self.assertEqual(output.read_text(), "previous contents\n")
                    self.assertCountEqual(path.iterdir(), [workbook, output])

    def test_large_valid_integer_revenue_remains_exact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            workbook, output = path / "input.xlsx", path / "output.csv"
            raw = lines().iloc[:1].copy()
            raw["Quantity"], raw["Price"] = 3_000_000_000, 3_000_000_000
            raw.to_excel(workbook, index=False, sheet_name=SOURCE_SHEET)
            result = self.run_cli(workbook, output)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(pd.read_csv(output)["Revenue"].tolist(), [9_000_000_000_000_000_000])

    def test_wrong_sheet_leaves_existing_csv_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            workbook, output = path / "input.xlsx", path / "output.csv"
            lines().to_excel(workbook, index=False, sheet_name="Year 2010-2011")
            output.write_text("previous contents\n")
            result = self.run_cli(workbook, output)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(SOURCE_SHEET, result.stderr)
            self.assertEqual(output.read_text(), "previous contents\n")

    def test_cli_does_not_overwrite_input_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            workbook = Path(directory) / "input.xlsx"
            lines().to_excel(workbook, index=False, sheet_name=SOURCE_SHEET)
            before = workbook.read_bytes()
            result = self.run_cli(workbook, workbook)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("must be different files", result.stderr)
            self.assertEqual(workbook.read_bytes(), before)

    def test_failed_csv_write_preserves_existing_file_and_removes_partial(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "output.csv"
            output.write_text("previous contents\n")

            def interrupted(staged, **_kwargs):
                staged.write_text("partial")
                raise OSError("simulated write failure")

            with patch.object(pd.DataFrame, "to_csv", side_effect=interrupted):
                with self.assertRaisesRegex(OSError, "simulated write failure"):
                    write_sales(clean_sales(lines()), output)
            self.assertEqual(output.read_text(), "previous contents\n")
            self.assertEqual(list(Path(directory).iterdir()), [output])


if __name__ == "__main__":
    unittest.main()

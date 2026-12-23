"""Build the retail sales CSV from the first year of UCI Online Retail II."""

import argparse
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import pandas as pd

SOURCE_SHEET = "Year 2009-2010"
SOURCE_COLUMNS = (
    "Invoice", "StockCode", "Description", "Quantity",
    "InvoiceDate", "Price", "Customer ID", "Country",
)
DATA = Path(__file__).resolve().parents[1] / "data"


def read_source(workbook):
    """Read the intended year, even if the workbook's sheet order changes."""
    return pd.read_excel(workbook, sheet_name=SOURCE_SHEET, engine="openpyxl")


def clean_sales(raw):
    """Retain known-customer sales with positive quantity and price."""
    missing = [column for column in SOURCE_COLUMNS if column not in raw]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))

    quantity = validated_amount(raw["Quantity"])
    price = validated_amount(raw["Price"])
    keep = (
        ~raw["Invoice"].astype(str).str.startswith("C")
        & raw["Customer ID"].notna()
        & quantity.gt(0)
        & price.gt(0)
    )
    sales = raw.loc[keep, list(SOURCE_COLUMNS)].copy()
    sales["Quantity"] = quantity.loc[keep]
    sales["Price"] = price.loc[keep]
    revenue = sales["Quantity"] * sales["Price"]
    if pd.api.types.is_integer_dtype(revenue):
        # Integer multiplication can wrap to a finite (even positive) number.
        # Compare exact Python-integer products only for integer-valued inputs.
        exact = sales["Quantity"].astype(object) * sales["Price"].astype(object)
        if revenue.astype(object).ne(exact).any():
            raise ValueError("Revenue overflow: Quantity × Price exceeds integer range")
    if revenue.isin([float("inf"), float("-inf")]).any():
        raise ValueError("Revenue overflow: Quantity × Price must be finite")
    sales["Revenue"] = revenue
    return sales


def validated_amount(column):
    """Keep missing values for the existing filter; reject corrupt amounts."""
    try:
        numeric = pd.to_numeric(column, errors="raise")
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{column.name} contains a nonnumeric value: {exc}") from exc
    if numeric.isin([float("inf"), float("-inf")]).any():
        raise ValueError(f"{column.name} contains an infinite value")
    return numeric


def write_sales(sales, output):
    """Write a complete CSV before replacing any previous output."""
    output = Path(output)
    with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as stream:
        staged = Path(stream.name)
    try:
        sales.to_csv(staged, index=False)
        os.replace(staged, output)
    finally:
        staged.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DATA / "online_retail.xlsx")
    parser.add_argument("--output", type=Path, default=DATA / "clean_retail.csv")
    args = parser.parse_args(argv)
    if args.input.resolve() == args.output.resolve():
        parser.error("--input and --output must be different files")
    try:
        raw = read_source(args.input)
        sales = clean_sales(raw)
        write_sales(sales, args.output)
    except (OSError, ValueError, BadZipFile) as exc:
        parser.exit(1, f"Retail cleaning failed: {exc}\n")
    print(f"{len(raw):,} raw rows -> {len(sales):,} sales rows: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

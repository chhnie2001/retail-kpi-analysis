"""Complete a retention table within a continuous observed sales window."""

import pandas as pd


def complete_observed_cohorts(counts, last_month):
    """Fill absent purchases with zero, leaving future months unknown.

    counts is a pivot of unique customers by first-purchase month (PeriodIndex)
    and one-based cohort age in months. The input snapshot is assumed to cover
    the calendar interval continuously through last_month, potentially partial.
    """
    if counts.empty:
        raise ValueError("Cohort counts require at least one observed purchase")
    last_month = pd.Period(last_month, freq="M")
    if 1 not in counts or counts[1].isna().any() or (counts[1] <= 0).any():
        raise ValueError("Every cohort must have a positive first-month size")
    max_age = last_month.ordinal - counts.index.min().ordinal + 1
    if max_age < 1 or (counts.index > last_month).any():
        raise ValueError("Observation end precedes a cohort")
    ages = pd.Index(range(1, max_age + 1), name=counts.columns.name)
    result = counts.reindex(columns=ages)
    observed = pd.DataFrame(
        [[month + (age - 1) <= last_month for age in ages]
         for month in result.index],
        index=result.index, columns=ages,
    )
    return result.fillna(0).where(observed)

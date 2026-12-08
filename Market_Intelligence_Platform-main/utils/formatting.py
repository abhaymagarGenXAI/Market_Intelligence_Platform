"""
Number formatting and financial-filter parsing.

Pure functions (no Streamlit import) so every page formats values the same way
and the filter rules can be unit tested.
"""

import math
import re

import pandas as pd

NA = "N/A"
LAKH = 100_000
CRORE = 10_000_000
BILLION = 1_000_000_000
LAKH_CRORE = 1_000_000_000_000


def _to_float(value):
    try:
        if value is None or pd.isna(value) or str(value).strip() == "":
            return None
        number = float(str(value).replace("₹", "").replace(",", "").replace("INR", "").strip())
    except (ValueError, TypeError):
        return None
    return number if math.isfinite(number) else None


def num(value, decimals=0):
    number = _to_float(value)
    return NA if number is None else f"{number:,.{decimals}f}"


def pct(value, decimals=2):
    """Format a source decimal fraction (0.12) as a percentage (12.00%)."""
    number = _to_float(value)
    return NA if number is None else f"{number * 100:,.{decimals}f}%"


def format_market_cap(value):
    """Rupees -> ₹ lakh crore (₹ crore for companies too small to show that way)."""
    amount = _to_float(value)
    if amount is None:
        return NA
    if abs(amount) < 0.01 * LAKH_CRORE:
        return f"₹{amount / CRORE:,.0f} crore"
    return f"₹{amount / LAKH_CRORE:,.2f} lakh crore"


def format_billion(value, decimals=2):
    number = _to_float(value)
    return NA if number is None else f"₹{number:,.{decimals}f} billion"


def format_per_share(value, decimals=2):
    number = _to_float(value)
    return NA if number is None else f"₹{number:,.{decimals}f}"


def format_ratio(value, decimals=2):
    number = _to_float(value)
    return NA if number is None else f"{number:,.{decimals}f}x"


BILLION_COLUMNS = {
    "Revenue (Billion)", "Net Revenue (Billion)", "EBITDA (Billion)",
    "PAT (Billion)", "PAT (FY-26)", "Debt (Billion)", "Cash (Billion)",
}
PERCENT_COLUMNS = {"Revenue Growth", "EBITDA Margin", "ROE", "ROCE"}
PER_SHARE_COLUMNS = {"LTP", "EPS", "EPS (FY-26)"}


def format_field(column, value):
    """Format any financial workbook column with its correct unit."""
    if column == "Market Cap":
        return format_market_cap(value)
    if column in BILLION_COLUMNS:
        return format_billion(value)
    if column in PERCENT_COLUMNS:
        return pct(value)
    if column in PER_SHARE_COLUMNS:
        return format_per_share(value)
    if column == "Debt Equity Ratio":
        return format_ratio(value)
    if column == "Sector Rank":
        return num(value)
    try:
        if value is None or pd.isna(value) or str(value).strip() == "":
            return NA
    except (TypeError, ValueError):
        pass
    return str(value)


# ------------------------------------------------------------
# Financial range filter
#
# Source units: Market Cap in rupees; Revenue/PAT/EBITDA/Debt/Cash in
# ₹ billion; growth/margins/ROE/ROCE as decimal fractions; EPS/LTP in rupees.
# `to_source_factor` converts a value typed in the display unit to source units.
# ------------------------------------------------------------

def _metric(column, unit, factor=1.0, negative=False, aliases=()):
    return {
        "column": column, "unit_label": unit, "to_source_factor": factor,
        "allow_negative": negative, "column_aliases": list(aliases),
    }


FINANCIAL_FILTER_METRICS = {
    "Market Capitalization": _metric("Market Cap", "₹ lakh", LAKH),
    "Revenue": _metric("Revenue (Billion)", "₹ billion"),
    "Net Revenue": _metric("Net Revenue (Billion)", "₹ billion"),
    "EBITDA": _metric("EBITDA (Billion)", "₹ billion", negative=True, aliases=["EBITDA"]),
    "Net Profit (PAT)": _metric("PAT (Billion)", "₹ billion", negative=True, aliases=["PAT"]),
    "Net Profit (FY-26)": _metric("PAT (FY-26)", "₹ billion", negative=True),
    "EPS": _metric("EPS", "₹ per share", negative=True),
    "EPS (FY-26)": _metric("EPS (FY-26)", "₹ per share", negative=True),
    "Last Traded Price (LTP)": _metric("LTP", "₹ per share"),
    "Revenue Growth": _metric("Revenue Growth", "%", 0.01, negative=True),
    "EBITDA Margin": _metric("EBITDA Margin", "%", 0.01, negative=True),
    "ROE": _metric("ROE", "%", 0.01, negative=True),
    "ROCE": _metric("ROCE", "%", 0.01, negative=True),
    "Debt": _metric("Debt (Billion)", "₹ billion"),
    "Cash": _metric("Cash (Billion)", "₹ billion"),
    "Debt-to-Equity Ratio": _metric("Debt Equity Ratio", "x", negative=True),
}


def resolve_metric_column(dataframe, config):
    for candidate in [config["column"]] + config.get("column_aliases", []):
        if candidate in dataframe.columns:
            return candidate
    normalized = {str(c).strip().casefold(): c for c in dataframe.columns}
    return normalized.get(config["column"].strip().casefold())


def financial_unit_help(metric_label):
    config = FINANCIAL_FILTER_METRICS[metric_label]
    unit = config["unit_label"]
    if config["column"] == "Market Cap":
        return ("Plain numbers are ₹ lakh. You can also type '5000 crore' "
                "or '2 lakh crore'.")
    if unit == "%":
        return "Enter percentage points: 12.5 means 12.5%."
    if unit == "₹ billion":
        return "Plain numbers are ₹ billion. You can also type '5000 crore'."
    if unit == "₹ per share":
        return "Enter rupees per share, for example 250 or 1.5k."
    return "Enter the ratio as a multiple: 1.25 or 1.25x."


_NUMBER_WORDS = {
    "k": 1_000, "thousand": 1_000,
    "mn": 1_000_000, "million": 1_000_000,
    "bn": BILLION, "billion": BILLION,
}
_INDIAN_UNITS = {"lakh": LAKH, "crore": CRORE, "lakh crore": LAKH_CRORE}


def parse_financial_value(value, metric_label, config):
    """Parse user input into the metric's display unit. Blank -> None."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    text = text.replace(",", "").replace("₹", "")
    text = re.sub(r"\b(inr|rs)\b\.?|\brs\.?(?=\s*[-+\d.])", "", text).strip()

    unit = config["unit_label"]
    if unit == "x":
        text = re.sub(r"\s*x$", "", text)
    elif unit == "%":
        text = re.sub(r"\s*%$", "", text)

    match = re.fullmatch(r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*([a-z .]*)", text.strip())
    if not match:
        raise ValueError(f"Cannot understand '{value}'. {financial_unit_help(metric_label)}")

    amount = float(match.group(1))
    suffix = match.group(2).replace(".", " ")
    suffix = re.sub(r"(?<![a-z])(lacs?|lakhs)(?![a-z])", "lakh", suffix)
    suffix = re.sub(r"(?<![a-z])(crores|cr)(?![a-z])", "crore", suffix)
    words = suffix.split()
    if not words:
        return amount

    multiplier = 1
    if words[0] in _NUMBER_WORDS:
        multiplier = _NUMBER_WORDS[words.pop(0)]
    indian_unit = " ".join(words)

    column = config["column"]
    is_money = column == "Market Cap" or column in BILLION_COLUMNS
    if indian_unit:
        if indian_unit not in _INDIAN_UNITS or not is_money:
            raise ValueError(
                f"'{value}' is not a valid unit for {metric_label}. "
                f"{financial_unit_help(metric_label)}"
            )
        rupees = amount * multiplier * _INDIAN_UNITS[indian_unit]
    else:
        if unit in {"%", "x"}:
            raise ValueError(f"'{value}' is not valid for {metric_label}. "
                             f"{financial_unit_help(metric_label)}")
        rupees = amount * multiplier

    if column == "Market Cap":
        return rupees / LAKH
    if column in BILLION_COLUMNS:
        return rupees / BILLION
    return rupees


def plain_number(value, rounding=None):
    """
    Text for a filter input: never scientific notation. rounding='down'/'up'
    keeps the data's own minimum/maximum inside the range.
    """
    scaled = value * 1_000_000
    if rounding == "down":
        value = math.floor(scaled) / 1_000_000
    elif rounding == "up":
        value = math.ceil(scaled) / 1_000_000
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return "0" if text in {"", "-0"} else text


def validate_range(lower, upper, config):
    if lower is None or upper is None:
        raise ValueError("Enter both a minimum and a maximum value.")
    if not config["allow_negative"] and (lower < 0 or upper < 0):
        raise ValueError("This metric cannot be negative.")
    if lower > upper:
        raise ValueError("Minimum value cannot exceed maximum value.")


def step_value(current, direction, config):
    """Value after pressing + (direction=1) or − (direction=-1)."""
    unit = config["unit_label"]
    if unit == "%":
        step = 1.0
    elif unit == "x":
        step = 0.1
    elif unit == "₹ per share":
        step = 10.0
    else:
        step = max(abs(current) * 0.05, 1.0)
    updated = current + direction * step
    return updated if config["allow_negative"] else max(0.0, updated)

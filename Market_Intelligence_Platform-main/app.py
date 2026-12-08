from pathlib import Path
import os
import json
import re
import hashlib

import numpy as np
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

st.set_page_config(
    page_title="Company Intelligence",
    page_icon=":material/domain:",
    layout="wide",
)

from utils.data_loader import (
    load_company_master,
    load_tech_knowledge,
    load_summary_technology_points,
    get_sectors,
    get_sector_companies,
)
from utils.tech_knowledge import TECHNOLOGY_PARAMETERS
from utils.company_keys import compute_company_key
from utils.formatting import (
    FINANCIAL_FILTER_METRICS,
    financial_unit_help,
    format_field,
    format_market_cap,
    format_billion,
    num,
    pct,
    parse_financial_value,
    plain_number,
    resolve_metric_column,
    step_value,
    validate_range,
)
from utils import ui

ui.inject_theme()


# ---------------------------------------------------------
# FILTER CALLBACKS
# ---------------------------------------------------------

def adjust_financial_value(key, direction, metric):
    config = FINANCIAL_FILTER_METRICS[metric]
    try:
        current = parse_financial_value(st.session_state.get(key, ""), metric, config)
    except ValueError:
        current = None
    st.session_state[key] = plain_number(step_value(current or 0.0, direction, config))


def apply_range(metric, lower_key, upper_key, state_key, error_key):
    config = FINANCIAL_FILTER_METRICS[metric]
    try:
        lower = parse_financial_value(st.session_state.get(lower_key, ""), metric, config)
        upper = parse_financial_value(st.session_state.get(upper_key, ""), metric, config)
        validate_range(lower, upper, config)
    except ValueError as error:
        st.session_state[error_key] = str(error)
        return
    st.session_state[state_key] = (lower, upper)
    st.session_state.pop(error_key, None)


def reset_range(lower_key, upper_key, state_key, error_key, data_min, data_max):
    st.session_state[lower_key] = plain_number(data_min, "down")
    st.session_state[upper_key] = plain_number(data_max, "up")
    st.session_state.pop(state_key, None)
    st.session_state.pop(error_key, None)


def results_table(company_df: pd.DataFrame) -> None:
    """Numeric columns stay numeric so that header-click sorting is correct."""
    table = pd.DataFrame(index=company_df.index)
    config = {}
    for column in ["Company", "Industry"]:
        if column in company_df.columns:
            table[column] = company_df[column]
    config["Company"] = st.column_config.TextColumn(pinned=True)

    numeric = [
        ("Market Cap", "Market Cap (₹ lakh cr)", 1e-12, "%.2f"),
        ("Revenue (Billion)", "Revenue (₹ bn)", 1, "%.2f"),
        ("Revenue Growth", "Revenue Growth", 100, "%.2f%%"),
        ("PAT (Billion)", "PAT (₹ bn)", 1, "%.2f"),
        ("EBITDA Margin", "EBITDA Margin", 100, "%.2f%%"),
        ("Sector Rank", "Sector Rank", 1, "%d"),
    ]
    for source, label, factor, fmt in numeric:
        if source in company_df.columns:
            table[label] = pd.to_numeric(company_df[source], errors="coerce") * factor
            config[label] = st.column_config.NumberColumn(format=fmt)

    st.dataframe(table, width="stretch", hide_index=True, column_config=config)


# ---------------------------------------------------------
# LOAD PROJECT DATA
# ---------------------------------------------------------

try:
    financial = load_company_master()
    kb = load_tech_knowledge()
    summary_technology = load_summary_technology_points()
except Exception as error:
    st.error(
        "Unable to load project data. Check that "
        "output/companies_final_financial_sector_ranked.xlsx and "
        "tech_matrix_output/NSE_BSE Companies.xlsx exist."
    )
    st.exception(error)
    st.stop()


# ---------------------------------------------------------
# SIDEBAR
# ---------------------------------------------------------

sectors = get_sectors(financial)

with st.sidebar:
    ui.sidebar_brand_and_nav()
    sector = (
        ui.shared_selectbox("Sector", sectors, "selected_sector", "shared_sector")
        if sectors else None
    )
    ui.sidebar_coverage(
        len(financial), sum(1 for p in kb.profiles.values() if p.total_points)
    )

ui.page_header(
    "Company Intelligence",
    "Screen NSE / BSE companies by financial value, then open a company's "
    "financial and technology profile.",
)

if not sector:
    st.warning("No sectors are available in the financial workbook.")
    st.stop()

sector_companies = get_sector_companies(financial, sector)


# ---------------------------------------------------------
# FINANCIAL SCREENER
# ---------------------------------------------------------

st.subheader("Financial screener")

filtered_companies = sector_companies.copy()
range_note = "No range applied"

with st.container(border=True):
    available_metrics = [
        label
        for label, config in FINANCIAL_FILTER_METRICS.items()
        if resolve_metric_column(sector_companies, config) is not None
    ]

    if not available_metrics:
        st.warning("No supported financial metric columns were found in the company data.")
    else:
        metric_label = ui.shared_selectbox(
            "Financial metric", available_metrics,
            "financial_filter_metric", "shared_metric",
        )
        config = FINANCIAL_FILTER_METRICS[metric_label]
        source_column = resolve_metric_column(sector_companies, config)
        unit_label = config["unit_label"]
        factor = float(config["to_source_factor"])

        numeric_source = pd.to_numeric(
            sector_companies[source_column], errors="coerce"
        ).replace([np.inf, -np.inf], np.nan)
        valid = numeric_source.dropna()

        if valid.empty:
            st.warning(f"No numeric values are available for {metric_label} in this sector.")
        else:
            data_min = float(valid.min()) / factor
            data_max = float(valid.max()) / factor

            scope = f"{sector}::{metric_label}"
            lower_key = f"financial_lower::{scope}"
            upper_key = f"financial_upper::{scope}"
            state_key = f"applied_range::{scope}"
            error_key = f"range_error::{scope}"
            applied = st.session_state.get(state_key)

            if lower_key not in st.session_state:
                st.session_state[lower_key] = (
                    plain_number(applied[0]) if applied else plain_number(data_min, "down")
                )
            if upper_key not in st.session_state:
                st.session_state[upper_key] = (
                    plain_number(applied[1]) if applied else plain_number(data_max, "up")
                )

            lower_col, upper_col = st.columns(2)
            for column, title, key, prefix in [
                (lower_col, "Minimum", lower_key, "lower"),
                (upper_col, "Maximum", upper_key, "upper"),
            ]:
                with column:
                    with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
                        st.text_input(
                            f"{title} ({unit_label})",
                            key=key,
                            help=financial_unit_help(metric_label),
                            width="stretch",
                        )
                        for symbol, direction, verb in [("−", -1, "Decrease"), ("+", 1, "Increase")]:
                            st.button(
                                symbol,
                                key=f"{prefix}_{direction}_{scope}",
                                help=f"{verb} {title.lower()} value",
                                on_click=adjust_financial_value,
                                args=(key, direction, metric_label),
                            )

            st.caption(
                f"{financial_unit_help(metric_label)} Data range in this sector: "
                f"{data_min:,.2f} to {data_max:,.2f} {unit_label}."
            )

            with st.container(horizontal=True, gap="small"):
                st.button(
                    "Apply filter",
                    type="primary",
                    key=f"apply_filter_{scope}",
                    icon=":material/filter_alt:",
                    on_click=apply_range,
                    args=(metric_label, lower_key, upper_key, state_key, error_key),
                )
                st.button(
                    "Reset",
                    key=f"reset_filter_{scope}",
                    icon=":material/restart_alt:",
                    on_click=reset_range,
                    args=(lower_key, upper_key, state_key, error_key, data_min, data_max),
                )

            if st.session_state.get(error_key):
                st.error(st.session_state[error_key])

            applied = st.session_state.get(state_key)
            if applied:
                low, high = applied[0] * factor, applied[1] * factor
                slack = max(abs(low), abs(high), 1.0) * 1e-12
                filtered_companies = sector_companies.loc[
                    numeric_source.between(low - slack, high + slack)
                ].copy()
                range_note = (
                    f"{metric_label}: {applied[0]:,.2f} to {applied[1]:,.2f} {unit_label}"
                )

ui.chips(
    [f"{len(filtered_companies):,} of {len(sector_companies):,} companies", sector, range_note],
    accent_first=True,
)

if filtered_companies.empty:
    st.warning("No companies fall within this range. Adjust the values or press Reset.")
    st.stop()

results_table(filtered_companies)


# ---------------------------------------------------------
# COMPANY SELECTION
# ---------------------------------------------------------

filtered_names = (
    filtered_companies["Company"].dropna().astype(str).drop_duplicates().tolist()
)
selected_name = ui.shared_selectbox(
    "Open a company profile", filtered_names,
    "company_detail_select", "shared_company",
)

st.divider()


# ---------------------------------------------------------
# COMPANY FINANCIAL PROFILE
# ---------------------------------------------------------

match = financial[financial["Company"].astype(str).eq(selected_name)]
row = match.iloc[0]

st.header(selected_name)
ui.chips(
    [
        str(value) for value in [
            format_field("NSE Symbol", row.get("NSE Symbol")),
            format_field("Sector", row.get("Sector")),
            format_field("Industry", row.get("Industry")),
            f"Sector rank #{num(row.get('Sector Rank'))}",
        ]
    ],
    accent_first=True,
)

ui.kpi_cards(
    [
        ("Market Cap", format_market_cap(row.get("Market Cap"))),
        ("Revenue", format_billion(row.get("Revenue (Billion)"))),
        ("Revenue Growth", pct(row.get("Revenue Growth"))),
        ("EBITDA Margin", pct(row.get("EBITDA Margin"))),
    ]
)

detail_columns = [
    column for column in [
        "LTP", "Market Cap", "Revenue (Billion)", "Revenue Growth",
        "Net Revenue (Billion)", "EBITDA (Billion)", "EBITDA Margin", "EPS",
        "PAT (Billion)", "EPS (FY-26)", "PAT (FY-26)", "ROE", "ROCE",
        "Debt (Billion)", "Cash (Billion)", "Debt Equity Ratio", "Financial Year",
    ]
    if column in financial.columns
]
with st.expander("All available financial data", expanded=True):
    ui.key_values(
        [(c.replace(" (Billion)", ""), format_field(c, row.get(c))) for c in detail_columns]
    )


# ---------------------------------------------------------
# GPT-OSS TECHNOLOGY SUMMARIZATION
# ---------------------------------------------------------

SUMMARY_CACHE_FILE = BASE_DIR / "output" / "technology_ui_summaries.json"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


def _get_secret_value(name: str, default: str = "") -> str:
    """Read settings from Streamlit secrets, then environment variables."""
    try:
        secret_value = st.secrets.get(name, "")
    except Exception:
        secret_value = ""
    return str(secret_value or os.getenv(name, default) or "").strip()


def _load_summary_cache() -> dict:
    try:
        if SUMMARY_CACHE_FILE.exists():
            with SUMMARY_CACHE_FILE.open("r", encoding="utf-8") as file:
                value = json.load(file)
                return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        pass
    return {}


def _save_summary_cache(cache: dict) -> None:
    SUMMARY_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary_file = SUMMARY_CACHE_FILE.with_suffix(".tmp")
    with temporary_file.open("w", encoding="utf-8") as file:
        json.dump(cache, file, ensure_ascii=False, indent=2)
    temporary_file.replace(SUMMARY_CACHE_FILE)


def _source_fingerprint(profile: dict) -> str:
    """Invalidate saved summaries when source Summary Points change."""
    stable_payload = json.dumps(
        profile.get("parameters", {}),
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(stable_payload.encode("utf-8")).hexdigest()


def _build_summary_prompt(profile: dict) -> tuple[str, dict]:
    """Build bounded evidence input and keep source pages outside the LLM."""
    source_parameters = {}
    page_map = {}

    for parameter in TECHNOLOGY_PARAMETERS:
        points = profile.get("parameters", {}).get(parameter, [])
        if not points:
            continue

        selected_points = []
        pages_for_parameter = []

        for point in points[:10]:
            text = str(point.get("text", "")).strip()
            if not text:
                continue

            pages = [
                str(page).strip()
                for page in point.get("pages", [])
                if str(page).strip()
            ]
            selected_points.append({"text": text[:900], "pages": pages})
            pages_for_parameter.extend(pages)

        if selected_points:
            source_parameters[parameter] = selected_points
            page_map[parameter] = sorted(
                set(pages_for_parameter),
                key=lambda x: (
                    not x.isdigit(),
                    int(x) if x.isdigit() else x,
                ),
            )

    payload = json.dumps(source_parameters, ensure_ascii=False)
    if len(payload) > 24000:
        source_parameters = {
            parameter: points[:5]
            for parameter, points in source_parameters.items()
        }
        payload = json.dumps(source_parameters, ensure_ascii=False)

    prompt = f"""You are a careful corporate technology analyst. Summarize the supplied annual-report technology evidence for one company.

Rules:
- Use ONLY facts in the supplied evidence. Do not add outside knowledge, assumptions, rankings, or invented numbers.
- Produce one concise summary per supplied technology parameter, ideally 1-2 sentences and no more than 55 words per parameter.
- Combine related points and remove repetition while retaining important company-specific actions, systems, initiatives, risks, investments, partnerships, and measurable facts.
- Do not turn a missing value into zero. If a supplied point says a value is not reported, preserve that distinction.
- Do not include page numbers in summary text; the application attaches source pages from the original evidence.
- Return ONLY valid JSON: an object whose keys are the exact parameter names supplied and whose values are plain-string summaries. Do not include markdown fences or extra keys.

Evidence by parameter:
{payload}
"""
    return prompt, page_map


def generate_gpt_oss_technology_summary(profile: dict) -> dict:
    """Generate and return a cached GPT-OSS summary per available parameter."""
    api_key = _get_secret_value("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. Add it to your .env file or Streamlit secrets."
        )

    from groq import Groq

    model = _get_secret_value("GROQ_MODEL", DEFAULT_GROQ_MODEL)
    effort = _get_secret_value("GROQ_REASONING_EFFORT", "low").lower()
    if effort not in {"low", "medium", "high"}:
        effort = "low"

    prompt, page_map = _build_summary_prompt(profile)
    if not page_map:
        return {
            "model": model,
            "parameters": {},
            "source_fingerprint": _source_fingerprint(profile),
        }

    client = Groq(api_key=api_key)
    kwargs = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You write grounded, concise corporate technology summaries "
                    "and follow JSON-only output instructions."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_completion_tokens": 4500,
        "extra_body": {"reasoning_effort": effort},
    }

    try:
        response = client.chat.completions.create(**kwargs)
    except Exception as exc:
        if (
            "reasoning_effort" in str(exc).lower()
            or "extra_body" in str(exc).lower()
        ):
            kwargs.pop("extra_body", None)
            response = client.chat.completions.create(**kwargs)
        else:
            raise

    content = (response.choices[0].message.content or "").strip()
    content = re.sub(
        r"^```(?:json)?\s*|\s*```$",
        "",
        content,
        flags=re.IGNORECASE,
    ).strip()

    try:
        summaries = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "GPT-OSS returned invalid JSON. Please try regenerating the summary."
        ) from exc

    if not isinstance(summaries, dict):
        raise RuntimeError("GPT-OSS returned an unexpected summary format.")

    parameter_results = {}
    for parameter, pages in page_map.items():
        summary_text = summaries.get(parameter, "")
        if isinstance(summary_text, list):
            summary_text = " ".join(str(item) for item in summary_text)

        summary_text = re.sub(r"\s+", " ", str(summary_text)).strip()
        if summary_text:
            parameter_results[parameter] = {
                "summary": summary_text,
                "pages": pages,
            }

    return {
        "model": model,
        "parameters": parameter_results,
        "source_fingerprint": _source_fingerprint(profile),
    }


# ---------------------------------------------------------
# TECHNOLOGY INTELLIGENCE
# ---------------------------------------------------------

st.subheader("Technology intelligence")

summary_key = compute_company_key(selected_name)
summary_profile = summary_technology.get(summary_key)

if not summary_profile or not summary_profile.get("parameters"):
    st.info("No technology evidence from the annual report is available for this company.")
    st.stop()

cache = _load_summary_cache()
source_fingerprint = _source_fingerprint(summary_profile)
cached_entry = cache.get(summary_key, {})

cache_is_current = (
    isinstance(cached_entry, dict)
    and cached_entry.get("source_fingerprint") == source_fingerprint
    and bool(cached_entry.get("parameters"))
)

if not cache_is_current:
    cached_entry = {}
    error_key = f"summary_error::{summary_key}"

    if not _get_secret_value("GROQ_API_KEY"):
        st.info(
            "AI summaries need a Groq API key. Add GROQ_API_KEY to the .env file "
            "in the project folder, then restart the app."
        )
        st.stop()

    # A failed request is remembered so that it is not repeated on every click.
    if error_key not in st.session_state:
        try:
            with st.spinner("Preparing technology insights…"):
                generated_entry = generate_gpt_oss_technology_summary(summary_profile)
            cached_entry = {
                "company": summary_profile.get("company", selected_name),
                **generated_entry,
            }
            cache = _load_summary_cache()
            cache[summary_key] = cached_entry
            try:
                _save_summary_cache(cache)
            except OSError:
                st.caption("The summary could not be saved to disk; it will be regenerated next time.")
        except Exception as error:
            st.session_state[error_key] = str(error)

    if error_key in st.session_state:
        st.error(f"Unable to generate the AI technology summary: {st.session_state[error_key]}")
        st.button(
            "Retry",
            icon=":material/refresh:",
            on_click=st.session_state.pop,
            args=(error_key, None),
        )
        st.stop()

ai_parameters = cached_entry.get("parameters", {})

if not ai_parameters:
    st.info("No AI summaries are available for the selected company yet.")
    st.stop()

cards = []
for parameter in TECHNOLOGY_PARAMETERS:
    item = ai_parameters.get(parameter)
    if not item:
        continue
    pages = ", ".join(str(page) for page in item.get("pages", []))
    footer = f'<div class="ci-pages">Source page(s): {ui.esc(pages)}</div>' if pages else ""
    cards.append(
        f'<div class="ci-card"><h4>{ui.esc(parameter)}</h4>'
        f'<p>{ui.esc(item.get("summary", "Summary unavailable."))}</p>{footer}</div>'
    )
ui.html_block(f'<div class="ci-grid ci-cards">{"".join(cards)}</div>')

missing_parameters = [p for p in TECHNOLOGY_PARAMETERS if p not in ai_parameters]
if missing_parameters:
    with st.expander(f"Parameters without source evidence ({len(missing_parameters)})"):
        ui.chips(missing_parameters)

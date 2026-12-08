from pathlib import Path
import os

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

st.set_page_config(
    page_title="Sector Comparison",
    page_icon=":material/compare_arrows:",
    layout="wide",
)

from utils.data_loader import (
    load_company_master,
    load_tech_knowledge,
    get_sectors,
    get_sector_leader,
    get_sector_companies,
)
from utils.tech_knowledge import TECHNOLOGY_PARAMETERS
from utils.formatting import format_field, format_market_cap
from utils import ui


DEFAULT_MODEL = "openai/gpt-oss-20b"

ui.inject_theme()


# ============================================================
# GROQ CONFIGURATION
# Reuses the same environment variables as the chatbot.
# ============================================================

def _get_secret(name: str, default: str = "") -> str:
    try:
        value = st.secrets.get(name, "")
    except Exception:
        value = ""

    return str(value or os.getenv(name, default) or "").strip()


def get_api_key() -> str:
    return _get_secret("GROQ_API_KEY")


def get_model() -> str:
    return _get_secret("GROQ_MODEL", DEFAULT_MODEL)


def get_reasoning_effort() -> str:
    value = _get_secret(
        "GROQ_REASONING_EFFORT",
        "low",
    ).lower()

    return value if value in {"low", "medium", "high"} else "low"


def get_groq_client() -> Groq:
    api_key = get_api_key()

    if not api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. Add it to your existing .env file "
            "or Streamlit Cloud Secrets."
        )

    return Groq(api_key=api_key)


def call_comparison_llm(prompt: str) -> str:
    """Call the same Groq model configured for the chatbot."""

    client = get_groq_client()

    messages = [
        {
            "role": "system",
            "content": (
                "You are a corporate intelligence analyst. "
                "Compare companies using only the supplied company data "
                "and annual-report technology evidence. "
                "Be balanced, precise, and transparent about missing data. "
                "Never invent figures, technology adoption, vendors, "
                "investments, achievements, citations, or page numbers."
            ),
        },
        {
            "role": "user",
            "content": prompt,
        },
    ]

    kwargs = {
        "model": get_model(),
        "messages": messages,
        "max_completion_tokens": 3000,
        "temperature": 0.3,
    }

    effort = get_reasoning_effort()

    if effort:
        kwargs["extra_body"] = {
            "reasoning_effort": effort,
        }

    try:
        response = client.chat.completions.create(**kwargs)

    except Exception as exc:
        # Match the chatbot's fallback for unsupported reasoning options.
        if (
            "reasoning_effort" in str(exc).lower()
            and "extra_body" in kwargs
        ):
            kwargs.pop("extra_body", None)
            response = client.chat.completions.create(**kwargs)
        else:
            raise

    answer = (
        response.choices[0].message.content or ""
    ).strip()

    if not answer:
        raise RuntimeError(
            "The LLM returned an empty comparison. Please try again."
        )

    return answer


# ============================================================
# DISPLAY HELPERS
# ============================================================

NOT_AVAILABLE = "Not available in supplied data"
NO_EVIDENCE = "No evidence in supplied technology workbooks"


def display_value(value):
    try:
        if value is None or pd.isna(value) or str(value).strip() == "":
            return NOT_AVAILABLE
    except (TypeError, ValueError):
        pass
    return str(value)


def with_unit(column, value):
    text = format_field(column, value)
    return NOT_AVAILABLE if text == "N/A" else text


def _point_line(point):
    pages = ", ".join(map(str, point.pages))
    # Tech Matrix points already end with their own "(p.12)" reference.
    if not pages or "(p." in point.text or "(pp." in point.text:
        return point.text
    return f"{point.text} (page {pages})"


def points_text(profile, parameter):
    points = profile.points.get(parameter, []) if profile else []
    if not points:
        return NO_EVIDENCE
    return "\n".join(f"• {_point_line(point)}" for point in points)


def points_cell(profile, parameter, visible=2):
    points = profile.points.get(parameter, []) if profile else []
    if not points:
        return '<span class="ci-na">No evidence found</span>'

    def items(chunk):
        return "".join(f"<li>{ui.esc(_point_line(p))}</li>" for p in chunk)

    markup = f"<ul>{items(points[:visible])}</ul>"
    if len(points) > visible:
        markup += (
            f"<details><summary>{len(points) - visible} more</summary>"
            f"<ul>{items(points[visible:])}</ul></details>"
        )
    return markup


def html_table(headers, rows, css_class):
    head = "".join(f"<th>{ui.esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in r) + "</tr>" for r in rows)
    ui.html_block(
        f'<div class="ci-table-wrap"><table class="ci-table {css_class}">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"
    )


def compact_evidence(profile, max_points_per_parameter=3):
    """Build bounded, page-labelled evidence for the LLM prompt."""

    if profile is None or profile.total_points == 0:
        return "No extracted technology evidence is available."

    sections = []

    for parameter in TECHNOLOGY_PARAMETERS:
        points = profile.points.get(parameter, [])

        if not points:
            continue

        lines = []

        for point in points[:max_points_per_parameter]:
            text = " ".join(str(point.text).split())

            # Limit the size of an individual evidence point.
            if len(text) > 650:
                text = text[:647].rsplit(" ", 1)[0] + "..."

            pages = (
                ", ".join(map(str, point.pages))
                if point.pages
                else "not specified"
            )

            lines.append(
                f"- {text} [Annual report page: {pages}]"
            )

        sections.append(
            f"{parameter}:\n" + "\n".join(lines)
        )

    if not sections:
        return "No extracted technology evidence is available."

    return "\n\n".join(sections)


# ============================================================
# BUILD LLM COMPARISON PROMPT
# ============================================================

def build_comparison_prompt(
    selected_name,
    leader_name,
    company_row,
    leader_row,
    company_profile,
    leader_profile,
):
    financial_params = [
        "LTP",
        "Market Cap",
        "Revenue (Billion)",
        "Revenue Growth",
        "Net Revenue (Billion)",
        "EBITDA (Billion)",
        "EBITDA Margin",
        "EPS",
        "PAT (Billion)",
        "EPS (FY-26)",
        "PAT (FY-26)",
        "ROE",
        "ROCE",
        "Debt (Billion)",
        "Cash (Billion)",
        "Debt Equity Ratio",
        "Financial Year",
        "Sector Rank",
    ]

    def financial_context(name, row):
        lines = [f"Company: {name}"]

        for parameter in financial_params:
            if parameter in row.index:
                lines.append(
                    f"{parameter}: {with_unit(parameter, row.get(parameter))}"
                )

        return "\n".join(lines)

    selected_evidence = compact_evidence(company_profile)
    leader_evidence = compact_evidence(leader_profile)

    same_company = selected_name == leader_name

    return f"""
Compare the following selected company with its sector leader.

SELECTED COMPANY
{financial_context(selected_name, company_row)}

SECTOR LEADER
{financial_context(leader_name, leader_row)}

SELECTED COMPANY — EXTRACTED ANNUAL-REPORT TECHNOLOGY EVIDENCE
{selected_evidence}

SECTOR LEADER — EXTRACTED ANNUAL-REPORT TECHNOLOGY EVIDENCE
{leader_evidence}

ANALYSIS REQUIREMENTS

1. Write an informative comparison using the supplied facts only.

2. Use these sections:
   - Executive Summary
   - Financial Comparison
   - Technology Comparison
   - Relative Strengths
   - Technology Gaps and Data Limitations
   - Overall Assessment

3. In the financial section, compare the available values and explain
   meaningful differences. Do not assume that a larger value always
   means better performance. Do not invent missing figures or
   calculate ratios when the underlying data is unavailable.

4. In the technology section, compare corresponding parameters such as
   Current Technology Adoption, Digital Transformation, R&D, Emerging
   Technologies, Cloud Adoption, Automation, Cybersecurity, AI,
   Technology Investments, Platforms & Systems, Tech Risk, and
   Talent & Skills, wherever evidence is available.

5. Identify actual similarities and differences. Explain the significance
   of a disclosed initiative only when the supplied evidence supports
   that interpretation.

6. Cite technology statements using the supplied annual-report page
   numbers, for example: (annual report, p. 125).
   Use only page numbers explicitly supplied with the evidence.
   Never fabricate citations.

7. If no evidence is supplied for a parameter, say:
   "No evidence found in the supplied technology workbooks."
   This does not establish that the company does not use the technology.

8. Distinguish missing evidence from a demonstrated weakness.
   Do not call a company technologically weak merely because its
   evidence collection is incomplete.

9. If evidence coverage differs between the companies, mention that
   limitation and avoid declaring a definitive technology winner.

10. If the selected company and sector leader are the same company,
    explain that a separate company-versus-leader comparison is not
    meaningful. Do not manufacture differences.

11. Do not repeat the full evidence excerpts. Explain the evidence
    in clear, natural language.

12. Keep the analysis detailed enough to be useful, with clear headings
    and concise paragraphs or bullets.
"""


# ============================================================
# LOAD DATA
# ============================================================

try:
    financial = load_company_master()
    kb = load_tech_knowledge()
except Exception as exc:
    st.error("Unable to load the supplied financial or technology data.")
    st.exception(exc)
    st.stop()


# ============================================================
# SIDEBAR
# ============================================================

sectors = get_sectors(financial)
sector = leader = selected = None
companies = financial.iloc[0:0]

with st.sidebar:
    ui.sidebar_brand_and_nav()

    if sectors:
        sector = ui.shared_selectbox("Sector", sectors, "comparison_sector", "shared_sector")
        companies = get_sector_companies(financial, sector)
        leader = get_sector_leader(financial, sector)
        company_names = companies["Company"].dropna().astype(str).drop_duplicates().tolist()
        if company_names:
            default_name = next(
                (n for n in company_names if n != str(leader.get("Company"))),
                company_names[0],
            )
            selected = ui.shared_selectbox(
                "Company", company_names, "comparison_company", "shared_company",
                default=default_name,
                skip=str(leader.get("Company")),
            )

    ui.sidebar_coverage(
        len(financial), sum(1 for p in kb.profiles.values() if p.total_points)
    )

ui.page_header(
    "Sector Comparison",
    "Benchmark a company against its sector leader using financial data and "
    "annual-report technology evidence.",
)

if not sector or leader is None or not selected:
    st.info("Select a sector and company to start comparison.")
    st.stop()

leader_name = str(leader["Company"])
company = companies[companies["Company"].astype(str).eq(selected)].iloc[0]
leader_profile = kb.get_profile(leader_name)
company_profile = kb.get_profile(selected)
selected_column = selected
leader_column = f"Sector Leader — {leader_name}"

st.subheader(f"{selected} vs {leader_name}")
ui.chips(
    [
        sector,
        f"Selected rank #{format_field('Sector Rank', company.get('Sector Rank'))}",
        f"{len(companies)} companies in sector",
    ],
    accent_first=True,
)

if selected == leader_name:
    st.info(
        "The selected company is the sector leader. Pick another company in the "
        "sidebar for a side-by-side comparison."
    )

ui.kpi_cards(
    [
        (f"Market Cap · {selected}", format_market_cap(company.get("Market Cap"))),
        (f"Market Cap · {leader_name} (leader)", format_market_cap(leader.get("Market Cap"))),
        (f"EBITDA Margin · {selected}", format_field("EBITDA Margin", company.get("EBITDA Margin"))),
        (f"EBITDA Margin · {leader_name} (leader)", format_field("EBITDA Margin", leader.get("EBITDA Margin"))),
    ]
)

financial_tab, technology_tab, benchmark_tab, analysis_tab = st.tabs(
    ["Financials", "Technology", "Benchmark", "AI analysis"]
)


# ============================================================
# FINANCIAL PARAMETERS
# ============================================================

financial_params = [
    "LTP", "Market Cap", "Revenue (Billion)", "Revenue Growth",
    "Net Revenue (Billion)", "EBITDA (Billion)", "EBITDA Margin", "EPS",
    "PAT (Billion)", "EPS (FY-26)", "PAT (FY-26)", "ROE", "ROCE",
    "Debt (Billion)", "Cash (Billion)", "Debt Equity Ratio", "Financial Year",
    "Sector Rank",
]
financial_params = [p for p in financial_params if p in financial.columns]

# The CSV keeps unrounded source values (Market Cap formatted, as before).
export_rows = []
for parameter in financial_params:
    convert = format_market_cap if parameter == "Market Cap" else display_value
    export_rows.append(
        {
            "Financial Parameter": parameter,
            selected_column: convert(company.get(parameter)),
            leader_column: convert(leader.get(parameter)),
        }
    )
fin_compare = pd.DataFrame(export_rows)

with financial_tab:
    html_table(
        ["Financial parameter", selected, f"{leader_name} (leader)"],
        [
            [
                ui.esc(p),
                ui.esc(format_field(p, company.get(p))),
                ui.esc(format_field(p, leader.get(p))),
            ]
            for p in financial_params
        ],
        "num",
    )
    st.download_button(
        "Download financial comparison CSV",
        fin_compare.to_csv(index=False).encode("utf-8-sig"),
        file_name="financial_comparison.csv",
        mime="text/csv",
        icon=":material/download:",
    )


# ============================================================
# TECHNOLOGY PARAMETERS
# ============================================================

tech_compare = pd.DataFrame(
    [
        {
            "Technology Parameter": parameter,
            selected_column: points_text(company_profile, parameter),
            leader_column: points_text(leader_profile, parameter),
        }
        for parameter in TECHNOLOGY_PARAMETERS
    ]
)

with technology_tab:
    html_table(
        ["Technology parameter", selected, f"{leader_name} (leader)"],
        [
            [ui.esc(p), points_cell(company_profile, p), points_cell(leader_profile, p)]
            for p in TECHNOLOGY_PARAMETERS
        ],
        "text",
    )
    st.download_button(
        "Download technology comparison CSV",
        tech_compare.to_csv(index=False).encode("utf-8-sig"),
        file_name="technology_comparison.csv",
        mime="text/csv",
        icon=":material/download:",
    )


# ============================================================
# SECTOR BENCHMARK CHART
# ============================================================

with benchmark_tab:
    st.caption("The selected company against the top 10 companies in the sector, in rank order.")

    control1, control2 = st.columns(2)
    with control1:
        metric_label = st.segmented_control(
            "Financial parameter", ["Market Cap", "Revenue"],
            default="Market Cap", key="benchmark_metric",
        )
    with control2:
        chart_type = st.segmented_control(
            "Chart type", ["Bar chart", "Line chart"],
            default="Bar chart", key="benchmark_chart_type",
        )

    # a segmented control returns None if its active option is clicked again
    metric_label = metric_label or "Market Cap"
    chart_type = chart_type or "Bar chart"

    metric_column, factor, axis_title = {
        "Market Cap": ("Market Cap", 1e-12, "Market cap (₹ lakh crore)"),
        "Revenue": ("Revenue (Billion)", 1.0, "Revenue (₹ billion)"),
    }[metric_label]

    # get_sector_companies() already returns rows ordered by Sector Rank.
    ranked = companies.drop_duplicates(subset=["Company"])
    benchmark_df = ranked.head(10)
    if selected not in set(benchmark_df["Company"].astype(str)):
        benchmark_df = pd.concat(
            [benchmark_df, ranked[ranked["Company"].astype(str) == selected]]
        )

    if metric_column not in benchmark_df.columns:
        st.warning(f"The selected financial metric '{metric_label}' is unavailable.")
    else:
        plot_df = pd.DataFrame(
            {
                "Company": benchmark_df["Company"].astype(str),
                "Value": pd.to_numeric(benchmark_df[metric_column], errors="coerce") * factor,
            }
        ).dropna()
        plot_df["Role"] = [
            "Selected" if n == selected else "Sector leader" if n == leader_name else "Peer"
            for n in plot_df["Company"]
        ]

        if plot_df.empty:
            st.info(f"No numeric values are available for {metric_label}.")
        else:
            order = plot_df["Company"].tolist()
            color = alt.Color(
                "Role:N",
                scale=alt.Scale(
                    domain=["Selected", "Sector leader", "Peer"],
                    range=[ui.ACCENT, ui.LEADER, ui.PEER],
                ),
                legend=alt.Legend(orient="top", title=None),
            )
            tooltip = [
                alt.Tooltip("Company:N"),
                alt.Tooltip("Value:Q", title=axis_title, format=",.2f"),
                alt.Tooltip("Role:N"),
            ]
            base = alt.Chart(plot_df)
            if chart_type == "Bar chart":
                chart = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.65}).encode(
                    y=alt.Y("Company:N", sort=order, title=None, axis=alt.Axis(labelLimit=180, labelOverlap=False)),
                    x=alt.X("Value:Q", title=axis_title),
                    color=color,
                    tooltip=tooltip,
                ).properties(height=max(260, 34 * len(plot_df)))
            else:
                x = alt.X("Company:N", sort=order, title=None,
                          axis=alt.Axis(labelAngle=-40, labelLimit=140))
                y = alt.Y("Value:Q", title=axis_title)
                chart = (
                    base.mark_line(color="#98A2B3", strokeWidth=2).encode(x=x, y=y)
                    + base.mark_circle(size=110, opacity=1).encode(
                        x=x, y=y, color=color, tooltip=tooltip)
                ).properties(height=420)
            st.altair_chart(chart, width="stretch")


# ============================================================
# LLM-GENERATED COMPARISON ANALYSIS
# ============================================================

analysis_tab.subheader("AI comparison analysis")

analysis_tab.caption(
    "An AI explanation of the differences. The Financials and Technology tabs "
    "remain the source-data view."
)

# A changed selection should not display an old company's explanation.
comparison_key = (
    str(sector),
    str(selected),
    str(leader_name),
)

if (
    st.session_state.get("llm_comparison_key")
    != comparison_key
):
    st.session_state.pop("llm_comparison_result", None)
    st.session_state["llm_comparison_key"] = comparison_key


with analysis_tab:
    if st.button(
        "Generate LLM Comparison",
        type="primary",
        key="generate_llm_comparison",
    ):

        if selected == leader_name:
            st.session_state["llm_comparison_result"] = (
                "### Comparison unavailable\n\n"
                "The selected company is also the sector leader. "
                "Select a different company to generate a meaningful "
                "company-versus-leader comparison."
            )

        else:
            try:
                prompt = build_comparison_prompt(
                    selected_name=selected,
                    leader_name=leader_name,
                    company_row=company,
                    leader_row=leader,
                    company_profile=company_profile,
                    leader_profile=leader_profile,
                )

                with st.spinner(
                    "Analysing the financial data and technology evidence..."
                ):
                    result = call_comparison_llm(prompt)

                st.session_state["llm_comparison_result"] = result

            except Exception as exc:
                error_text = str(exc)

                if (
                    "tokens per day" in error_text.lower()
                    or "tpd" in error_text.lower()
                ):
                    st.error(
                        "The configured Groq daily token quota has been "
                        "reached. Please try again after the quota resets."
                    )

                elif (
                    "413" in error_text
                    or "rate_limit" in error_text.lower()
                    or "rate limit" in error_text.lower()
                ):
                    st.error(
                        "The Groq request exceeded a model or rate limit. "
                        "Try again later or review the model quota."
                    )

                else:
                    st.error(
                        "Unable to generate the LLM comparison. "
                        "Check the existing Groq configuration and try again."
                    )

                    with st.expander("Technical details"):
                        st.code(error_text)


    # Show the result below the tables and chart.
    llm_result = st.session_state.get(
        "llm_comparison_result"
    )

    if llm_result:
        st.subheader(
            f"Analysis: {selected} vs {leader_name}"
        )
        st.markdown(ui.md_safe(llm_result))

        st.download_button(
            "Download LLM comparison as Markdown",
            data=llm_result.encode("utf-8"),
            file_name="llm_comparison.md",
            mime="text/markdown",
        )
    else:
        st.info(
            "Click **Generate LLM Comparison** to create an explanation "
            "based on the currently selected companies and the supplied data."
        )


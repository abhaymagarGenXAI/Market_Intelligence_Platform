"""Shared look and feel: theme CSS, sidebar, headers, cards and safe text."""

import html
import re

import streamlit as st

ACCENT = "#4F46E5"
LEADER = "#0D9488"
PEER = "#CBD2DC"

PAGES = [
    ("app.py", "Company Intelligence", ":material/domain:"),
    ("pages/1_Comparison.py", "Sector Comparison", ":material/compare_arrows:"),
    ("pages/2_Chatbot.py", "AI Assistant", ":material/forum:"),
]

_CSS = """
<style>
:root {
  --ci-border: #E4E7EC; --ci-muted: #667085; --ci-text: #101828;
  --ci-surface: #FFFFFF; --ci-subtle: #F9FAFB; --ci-accent: #4F46E5;
  --ci-accent-soft: #EEF2FF; --ci-shadow: 0 1px 2px rgba(16,24,40,.05);
}
.block-container { max-width: 1320px; padding: 3.5rem 2rem 4rem; }
[data-testid="stSidebar"] { border-right: 1px solid var(--ci-border); }
h1, h2, h3, h4 { letter-spacing: -0.015em; }
h1 { font-size: 1.75rem !important; font-weight: 650 !important; padding-bottom: .15rem !important; }
h2 { font-size: 1.25rem !important; font-weight: 640 !important; }
h3 { font-size: 1.05rem !important; font-weight: 620 !important; }

.stButton > button, .stDownloadButton > button { font-weight: 550; box-shadow: var(--ci-shadow); }
[data-testid="stVerticalBlockBorderWrapper"] { box-shadow: var(--ci-shadow); }
[data-testid="stExpander"] details { background: var(--ci-surface); }

.ci-brand { display:flex; gap:.6rem; align-items:center; margin-bottom:.75rem; }
.ci-logo { width:34px; height:34px; border-radius:9px; display:grid; place-items:center;
  background:linear-gradient(135deg,#4F46E5,#0D9488); color:#fff; font-weight:700; font-size:.85rem; }
.ci-brand b { display:block; font-size:.95rem; line-height:1.15; color:var(--ci-text); }
.ci-brand span { font-size:.75rem; color:var(--ci-muted); }
.ci-label { font-size:.7rem; font-weight:650; letter-spacing:.07em; text-transform:uppercase;
  color:var(--ci-muted); margin:.5rem 0 .25rem; }
.ci-stats { display:grid; grid-template-columns:1fr 1fr; gap:.5rem; }
.ci-stats div { background:var(--ci-surface); border:1px solid var(--ci-border);
  border-radius:10px; padding:.55rem .7rem; }
.ci-stats b { display:block; font-size:1.1rem; color:var(--ci-text); }
.ci-stats span { font-size:.72rem; color:var(--ci-muted); }

.ci-sub { color:var(--ci-muted); font-size:.92rem; margin:0 0 .5rem; }
.ci-chips { display:flex; flex-wrap:wrap; gap:.4rem; margin:.15rem 0 .5rem; }
.ci-chip { border:1px solid var(--ci-border); background:var(--ci-surface); border-radius:999px;
  padding:.18rem .65rem; font-size:.76rem; color:#344054; }
.ci-chip.accent { background:var(--ci-accent-soft); border-color:#C7D2FE; color:#3730A3; font-weight:600; }

.ci-grid { display:grid; gap:.75rem; margin-bottom:.5rem; }
.ci-kpis { grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); }
.ci-cards { grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); }
.ci-card { background:var(--ci-surface); border:1px solid var(--ci-border); border-radius:12px;
  padding:1rem 1.1rem; box-shadow:var(--ci-shadow); min-width:0; }
.ci-card .k { font-size:.76rem; color:var(--ci-muted); font-weight:550; }
.ci-card .v { font-size:1.45rem; font-weight:650; letter-spacing:-.02em; color:var(--ci-text);
  margin-top:.2rem; overflow-wrap:anywhere; }
.ci-card h4 { font-size:.9rem !important; margin:0 0 .45rem; padding:0 !important; }
.ci-card p { font-size:.85rem; line-height:1.6; color:#344054; margin:0; overflow-wrap:anywhere; }
.ci-pages { margin-top:.7rem; font-size:.73rem; color:var(--ci-muted);
  border-top:1px solid #F2F4F7; padding-top:.5rem; }

.ci-kv { display:grid; grid-template-columns:repeat(auto-fill,minmax(190px,1fr));
  gap:1px; background:var(--ci-border); border:1px solid var(--ci-border);
  border-radius:10px; overflow:hidden; }
.ci-kv div { background:var(--ci-surface); padding:.6rem .8rem; min-width:0; }
.ci-kv span { display:block; font-size:.72rem; color:var(--ci-muted); }
.ci-kv b { font-size:.9rem; font-weight:600; color:var(--ci-text); overflow-wrap:anywhere; }
.ci-kv i { display:block; background:var(--ci-surface); }

.ci-table-wrap { border:1px solid var(--ci-border); border-radius:12px; overflow:auto;
  background:var(--ci-surface); max-height:640px; margin-bottom:.75rem; }
.ci-table { width:100%; border-collapse:separate; border-spacing:0; margin:0 !important; font-size:.85rem; }
.ci-table th { position:sticky; top:0; background:var(--ci-subtle); text-align:left; font-weight:600;
  color:#475467; padding:.65rem .85rem; border:0 !important;
  border-bottom:1px solid var(--ci-border) !important; }
.ci-table td { padding:.65rem .85rem; vertical-align:top; border:0 !important;
  border-bottom:1px solid #F2F4F7 !important; line-height:1.55; }
.ci-table tr:last-child td { border-bottom:0 !important; }
.ci-table td:first-child { font-weight:600; color:#344054; width:18%; min-width:130px; }
.ci-table.num td:not(:first-child), .ci-table.num th:not(:first-child) { text-align:right;
  font-variant-numeric:tabular-nums; }
.ci-table.text td:not(:first-child) { min-width:240px; width:41%; }
.ci-table ul { margin:0; padding-left:1rem; }
.ci-table li { margin:0 0 .35rem; font-size:.82rem; }
.ci-table details summary { cursor:pointer; color:var(--ci-accent); font-size:.78rem; }
.ci-na { color:#98A2B3; }

[data-testid="stChatMessage"] { border:1px solid var(--ci-border); border-radius:14px;
  padding:1rem 1.1rem; background:var(--ci-surface); box-shadow:var(--ci-shadow); }
[data-testid="stChatMessage"] table { font-size:.85rem; }
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] { overflow-x:auto; }

@media (max-width: 640px) {
  .block-container { padding: 3.25rem .9rem 5rem; }
  h1 { font-size:1.4rem !important; }
  .ci-card .v { font-size:1.2rem; }
  .ci-kpis { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .ci-cards { grid-template-columns:1fr; }
}
</style>
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def md_safe(text: str) -> str:
    """
    Make generated / extracted text safe for st.markdown: '$' would start a
    LaTeX block, and '<br>' would be shown literally inside tables.
    """
    text = re.sub(r"<br\s*/?>", " • ", str(text or ""), flags=re.I)
    return re.sub(r"(?<!\\)\$", r"\\$", text)


def html_block(markup: str) -> None:
    st.html(markup)


def inject_theme() -> None:
    st.html(_CSS)


def sidebar_brand_and_nav() -> None:
    """Call inside `with st.sidebar:`."""
    html_block(
        '<div class="ci-brand"><div class="ci-logo">CI</div><div>'
        "<b>Corporate Intelligence</b><span>NSE / BSE research</span></div></div>"
    )
    for path, label, icon in PAGES:
        st.page_link(path, label=label, icon=icon)
    st.divider()


def sidebar_coverage(companies: int, profiles: int) -> None:
    html_block(
        '<div class="ci-label">Data coverage</div><div class="ci-stats">'
        f"<div><b>{companies:,}</b><span>Companies</span></div>"
        f"<div><b>{profiles:,}</b><span>Tech profiles</span></div></div>"
    )


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    html_block(f'<p class="ci-sub">{esc(subtitle)}</p>')


def chips(items, accent_first: bool = False) -> None:
    parts = [
        f'<span class="ci-chip{" accent" if accent_first and i == 0 else ""}">{esc(item)}</span>'
        for i, item in enumerate(items)
    ]
    html_block(f'<div class="ci-chips">{"".join(parts)}</div>')


def kpi_cards(items) -> None:
    cards = "".join(
        f'<div class="ci-card"><div class="k">{esc(k)}</div><div class="v">{esc(v)}</div></div>'
        for k, v in items
    )
    html_block(f'<div class="ci-grid ci-kpis">{cards}</div>')


def key_values(items) -> None:
    cells = "".join(f"<div><span>{esc(k)}</span><b>{esc(v)}</b></div>" for k, v in items)
    html_block(f'<div class="ci-kv">{cells}{"<i></i>" * 6}</div>')


def shared_selectbox(label, options, widget_key, shared_key, default=None, skip=None):
    """A selectbox whose value survives switching between pages."""
    if st.session_state.get(widget_key) not in options:
        remembered = st.session_state.get(shared_key)
        fallback = default if default in options else options[0]
        usable = remembered in options and remembered != skip
        st.session_state[widget_key] = remembered if usable else fallback
    value = st.selectbox(label, options, key=widget_key)
    st.session_state[shared_key] = value
    return value

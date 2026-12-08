"""
Run from the project folder:  python -m pytest tests -q
The Groq API is replaced by a stub, so no key or network is needed.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from utils.formatting import (  # noqa: E402
    FINANCIAL_FILTER_METRICS as M, parse_financial_value, plain_number, validate_range,
)

CALLS = []


class FakeGroq:
    def __init__(self, **_):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        CALLS.append(kwargs)
        system = kwargs["messages"][0]["content"]
        text = "Stub answer with $5 and $6."
        if "JSON-only" in system:
            text = json.dumps({"AI": "Stub summary."})
        message = SimpleNamespace(content=text)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason="stop")])


@pytest.fixture(autouse=True)
def stub_groq(monkeypatch):
    import groq
    import utils.chatbot

    CALLS.clear()
    monkeypatch.setattr(groq, "Groq", FakeGroq)
    monkeypatch.setattr(utils.chatbot, "Groq", FakeGroq)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    # never write to the real summary cache
    real_replace = Path.replace
    monkeypatch.setattr(
        Path, "replace",
        lambda self, target: self.unlink() if self.suffix == ".tmp" else real_replace(self, target),
    )


def run(page="app.py"):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
    if page != "app.py":
        # sub-pages must be opened through the entry point for page links to resolve
        at.switch_page(page)
    at.run()
    assert not at.exception, at.exception
    return at


# ---------------- parsing ----------------

@pytest.mark.parametrize("metric,text,expected", [
    ("Revenue", "5000 crore", 50),
    ("Revenue", "5k crore", 50),
    ("Revenue", "5000cr", 50),
    ("Revenue", "1 lakh crore", 1000),
    ("Revenue", "100 billion", 100),
    ("Revenue", "₹1,000", 1000),
    ("Revenue", "Rs. 250", 250),
    ("Market Capitalization", "5 lakh crore", 50_000_000),
    ("Market Capitalization", "5 billion", 50_000),
    ("Debt-to-Equity Ratio", "1.25x", 1.25),
    ("Revenue Growth", "-12.5%", -12.5),
    ("EPS", "1.5k", 1500),
])
def test_parse(metric, text, expected):
    assert parse_financial_value(text, metric, M[metric]) == pytest.approx(expected)


@pytest.mark.parametrize("metric,text", [
    ("Revenue", "abc"), ("EPS", "5 crore"), ("ROE", "5 billion"),
])
def test_parse_rejects(metric, text):
    with pytest.raises(ValueError):
        parse_financial_value(text, metric, M[metric])


def test_plain_number_and_ranges():
    assert "e" not in plain_number(184691190.5)
    validate_range(-50, 10, M["ROE"])
    with pytest.raises(ValueError):
        validate_range(-1, 10, M["Revenue"])
    with pytest.raises(ValueError):
        validate_range(10, 1, M["ROE"])


# ---------------- data ----------------

def test_one_leader_per_sector_and_ebitda_loaded():
    from utils.data_loader import load_company_master

    df = load_company_master()
    assert "EBITDA (Billion)" in df.columns
    ranked = df.dropna(subset=["Sector"])
    assert (ranked[ranked["Sector Rank"] == 1].groupby("Sector").size() == 1).all()
    assert (ranked.groupby("Sector")["Sector Leader"].nunique() == 1).all()


# ---------------- company page ----------------

def inputs(at):
    return {t.key.split("::")[0]: t for t in at.text_input}


def button(at, label):
    return next(b for b in at.button if b.label == label)


def count_chip(at):
    return next(h.proto.body for h in at.get("html") if " companies</span>" in h.proto.body)


def apply_defaults(at, where):
    button(at, "Apply filter").click().run()
    assert not at.exception, (where, at.exception)
    assert not [e for e in at.error if "technology summary" not in e.value], where


def test_every_metric_applies_with_default_range(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    at = run()
    for metric in at.selectbox(key="financial_filter_metric").options:
        at.selectbox(key="financial_filter_metric").set_value(metric).run()
        apply_defaults(at, metric)


def test_every_sector_applies_with_default_range(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    at = run()
    for sector in at.selectbox(key="selected_sector").options:
        at.selectbox(key="selected_sector").set_value(sector).run()
        apply_defaults(at, sector)


def test_filter_apply_invalid_reset_and_steppers():
    at = run()
    total = count_chip(at)
    at.selectbox(key="financial_filter_metric").set_value("Revenue").run()
    inputs(at)["financial_lower"].set_value("20000 crore")
    button(at, "Apply filter").click().run()
    assert count_chip(at) != total and not at.error

    inputs(at)["financial_lower"].set_value("nonsense")
    button(at, "Apply filter").click().run()
    assert "Cannot understand" in at.error[0].value

    button(at, "Reset").click().run()
    assert not at.error and "No range applied" in count_chip(at)

    inputs(at)["financial_lower"].set_value("100")
    next(b for b in at.button if b.label == "+").click().run()
    assert inputs(at)["financial_lower"].value == "105"
    next(b for b in at.button if b.label == "−").click().run()
    assert inputs(at)["financial_lower"].value == "99.75"


def test_empty_result_can_be_reset():
    at = run()
    inputs(at)["financial_lower"].set_value("999999999999")
    inputs(at)["financial_upper"].set_value("999999999999")
    button(at, "Apply filter").click().run()
    assert "No companies" in at.warning[0].value
    button(at, "Reset").click().run()
    assert not at.warning


def test_sector_change_does_not_carry_range_over():
    at = run()
    inputs(at)["financial_lower"].set_value("2 lakh crore")
    button(at, "Apply filter").click().run()
    sectors = at.selectbox(key="selected_sector").options
    at.selectbox(key="selected_sector").set_value(sectors[1]).run()
    assert "No range applied" in count_chip(at)


def test_no_api_key_makes_no_llm_call(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    at = run()
    for name in at.selectbox(key="company_detail_select").options[:4]:
        at.selectbox(key="company_detail_select").set_value(name).run()
        assert not at.exception
    assert not CALLS


# ---------------- comparison page ----------------

def test_comparison_all_sectors_and_controls():
    at = run("pages/1_Comparison.py")
    for sector in at.selectbox(key="comparison_sector").options:
        at.selectbox(key="comparison_sector").set_value(sector).run()
        assert not at.exception, (sector, at.exception)
    companies = at.selectbox(key="comparison_company")
    companies.set_value(companies.options[-1]).run()
    for metric in ["Revenue", "Market Cap"]:
        for chart in ["Line chart", "Bar chart"]:
            at.session_state["benchmark_metric"] = metric
            at.session_state["benchmark_chart_type"] = chart
            at.run()
            assert not at.exception
    button(at, "Generate LLM Comparison").click().run()
    assert not at.exception and not at.error
    assert any("Stub answer" in m.value for m in at.markdown)
    prompt = CALLS[-1]["messages"][1]["content"]
    assert "lakh crore" in prompt and "%" in prompt and "EBITDA (Billion): ₹" in prompt


def test_comparison_when_company_is_leader():
    at = run("pages/1_Comparison.py")
    box = at.selectbox(key="comparison_company")
    box.set_value(box.options[0]).run()
    button(at, "Generate LLM Comparison").click().run()
    assert not at.exception and not CALLS


def test_opening_comparison_from_home_does_not_compare_leader_with_itself():
    at = run()
    at.switch_page("pages/1_Comparison.py").run()
    box = at.selectbox(key="comparison_company")
    assert not at.exception and box.value != box.options[0]


# ---------------- chatbot page ----------------

def ask(at, question):
    at.chat_input[0].set_value(question).run()
    assert not at.exception, at.exception
    return at.session_state["messages"][-1]


@pytest.mark.parametrize("question", [
    "Which companies mention SAP?",
    "Compare SAP and Oracle across companies",
    "ICICI Bank revenue and EPS",
    "Compare ICICI Bank and State Bank of India technology",
    "Healthcare sector leader technology overview",
    "How is UltraTech Cement using AI?",
    "latest news on Infosys",
    "I am hungry",
    "revenue",
])
def test_chat_questions(question):
    reply = ask(run("pages/2_Chatbot.py"), question)
    assert reply["role"] == "assistant" and reply["content"] and not reply["error"]


def test_chat_compare_two_companies_adds_no_leader():
    reply = ask(run("pages/2_Chatbot.py"), "Compare Tata Steel and JSW Steel revenue")
    assert sorted(reply["companies"]) == ["JSW Steel Ltd.", "Tata Steel Ltd."]


def test_chat_company_name_does_not_pull_in_a_sector():
    reply = ask(run("pages/2_Chatbot.py"), "Adani Energy Solutions technology")
    assert reply["companies"] == ["Adani Energy Solutions Ltd."]


def test_chat_suggestion_and_clear():
    at = run("pages/2_Chatbot.py")
    at.button(key="suggestion_1").click().run()
    assert len(at.session_state["messages"]) == 2
    at.button(key="clear_chat").click().run()
    assert at.session_state["messages"] == []


def test_chat_without_key_explains_itself(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "")
    reply = ask(run("pages/2_Chatbot.py"), "ICICI Bank revenue")
    assert reply["error"] and "GROQ_API_KEY" in reply["content"]

import json
import sys
import types

import pytest


def run(tools, name, **args):
    return tools.execute(name, json.dumps(args))


@pytest.mark.parametrize("expression,expected", [
    ("2+2*5", 12), ("0.1+0.2", 0.3), ("2^10", 1024), ("sqrt(144) + pi*0", 12),
    ("factorial(5)", 120), ("-7//2", -4), ("0.18 * 45750", 8235),
])
def test_calculator(tools, expression, expected):
    ok, result = run(tools, "calculator", expression=expression)
    assert ok and result["result"] == expected


@pytest.mark.parametrize("expression", [
    "1/0", "__import__('os').system('echo hi')", "open('x')", "().__class__", "'a'*3",
    "9**9**9", "10.0**10000", "factorial(100000)", "(-8)**(1/3)", "2 +", "", "1" * 400,
    "[1,2]", "x + 1", "True + 1", "-" * 299 + "1",
])
def test_calculator_rejects_bad_input(tools, expression):
    ok, result = run(tools, "calculator", expression=expression)
    if expression == "-" * 299 + "1":
        assert ok or "error" in result  # deep nesting must not crash
    else:
        assert not ok and result["error"]


@pytest.mark.parametrize("name,raw", [
    ("nope", "{}"), ("calculator", "not json"), ("calculator", "[1]"),
    ("calculator", "{}"), ("calculator", '{"expression": 5}'),
    ("calculator", '{"expression": "1", "extra": 1}'),
    ("unit_converter", '{"value": "abc", "from_unit": "m", "to_unit": "km"}'),
    ("unit_converter", '{"value": 1, "from_unit": "parsec", "to_unit": "km"}'),
])
def test_registry_validation(tools, name, raw):
    ok, result = tools.execute(name, raw)
    assert not ok and result["error"]


def test_every_schema_is_well_formed(tools):
    names = {s["function"]["name"] for s in tools.schemas()}
    assert {"calculator", "web_search", "current_time", "days_between", "unit_converter",
            "save_note", "list_notes", "delete_note", "text_stats"} <= names
    for schema in tools.schemas():
        params = schema["function"]["parameters"]
        assert set(params["required"]) <= set(params["properties"])


def test_custom_tools(tools):
    assert run(tools, "unit_converter", value="100", from_unit="C", to_unit="F")[1]["result"] == 212
    assert run(tools, "unit_converter", value=5, from_unit="km", to_unit="m")[1]["result"] == 5000
    assert not run(tools, "unit_converter", value=5, from_unit="km", to_unit="kg")[0]
    assert run(tools, "days_between", start="2026-12-26", end="2027-01-01")[1]["days"] == 6
    assert not run(tools, "days_between", start="tomorrow", end="2027-01-01")[0]
    assert run(tools, "current_time", timezone="Asia/Karachi")[1]["iso"].endswith("+05:00")
    assert not run(tools, "current_time", timezone="Mars/Base")[0]
    assert run(tools, "text_stats", text="Hello there. Bye!")[1]["words"] == 3


def test_notes_lifecycle(tools):
    saved = run(tools, "save_note", text="buy milk")[1]
    assert run(tools, "list_notes", keyword="MILK")[1]["count"] == 1
    assert run(tools, "delete_note", note_id=saved["id"])[0]
    assert run(tools, "list_notes")[1]["count"] == 0
    assert not run(tools, "delete_note", note_id=999)[0]


# The search package is replaced here, so these check our handling, not DuckDuckGo.
def fake_ddgs(monkeypatch, behaviour):
    class DDGS:
        def __init__(self, **kwargs):
            pass

        def text(self, query, max_results):
            return behaviour(query, max_results)

    monkeypatch.setitem(sys.modules, "ddgs", types.SimpleNamespace(DDGS=DDGS))


def test_web_search_formats_and_filters(tools, monkeypatch):
    fake_ddgs(monkeypatch, lambda q, n: [
        {"title": "A", "href": "https://a.example", "body": "x" * 999},
        {"title": "bad", "href": "javascript:alert(1)", "body": ""}])
    ok, result = run(tools, "web_search", query="test")
    assert ok and [r["url"] for r in result["results"]] == ["https://a.example"]
    assert len(result["results"][0]["snippet"]) == 350


def test_web_search_errors(tools, monkeypatch):
    def boom(q, n):
        raise RuntimeError("rate limited")

    fake_ddgs(monkeypatch, boom)
    ok, result = run(tools, "web_search", query="test")
    assert not ok and "rate limit" in result["error"]
    assert not run(tools, "web_search", query="  ")[0]


def test_web_search_missing_package(tools, monkeypatch):
    monkeypatch.setitem(sys.modules, "ddgs", None)
    ok, result = run(tools, "web_search", query="test")
    assert not ok and "pip install" in result["error"]

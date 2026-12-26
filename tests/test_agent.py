import json

from nevic.agent import Agent
from nevic.config import Settings
from nevic.llm import GroqClient
from nevic.memory import build_history

from .fake_groq import call, say


def agent_for(settings, tools, **kwargs):
    return Agent(GroqClient(settings, sleep=lambda s: None), tools, **kwargs)


def test_direct_answer_without_tools(groq, settings, tools):
    groq.replies = [say("Hello!")]
    events = list(agent_for(settings, tools).run([], "hi"))
    assert events == [{"type": "final", "content": "Hello!"}]
    sent = groq.requests[0]
    assert sent["path"].endswith("/chat/completions") and sent["auth"] == "Bearer test-key"
    assert sent["body"]["tool_choice"] == "auto" and sent["body"]["tools"]


def test_tool_round_trip(groq, settings, tools):
    groq.replies = [call("calculator", {"expression": "6*7"}), say("It is 42.")]
    events = list(agent_for(settings, tools).run([], "6*7?"))
    assert [e["type"] for e in events] == ["tool_start", "tool_result", "final"]
    assistant, result = groq.requests[1]["body"]["messages"][-2:]
    assert assistant["tool_calls"][0]["id"] == result["tool_call_id"] == "call_1"
    assert result["role"] == "tool" and json.loads(result["content"])["result"] == 42


def test_tool_error_goes_back_to_model(groq, settings, tools):
    groq.replies = [call("calculator", {"expression": "1/0"}), say("Cannot divide by zero.")]
    events = list(agent_for(settings, tools).run([], "1/0"))
    assert events[1]["ok"] is False and events[-1]["type"] == "final"
    assert "Division by zero" in groq.requests[1]["body"]["messages"][-1]["content"]


def test_loop_is_limited(groq, settings, tools):
    groq.replies = [call("current_time", {}), call("current_time", {}), say("done")]
    events = list(agent_for(settings, tools, max_steps=2).run([], "loop"))
    assert events[-1]["content"] == "done"
    assert groq.requests[-1]["body"]["tool_choice"] == "none"


def test_history_is_sent_for_context(groq, settings, tools):
    groq.replies = [say("Ali")]
    history = [{"role": "user", "content": "My name is Ali"},
               {"role": "assistant", "content": "Hi Ali"}]
    list(agent_for(settings, tools).run(history, "What is my name?"))
    roles = [m["role"] for m in groq.requests[0]["body"]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]


def test_retries_and_errors(groq, settings, tools):
    bad_call = (400, {"error": {"code": "tool_use_failed", "message": "x"}}, {})
    limited = (429, {"error": {"message": "slow"}}, {"retry-after": "1"})
    groq.replies = [bad_call, limited, say("recovered")]
    assert list(agent_for(settings, tools).run([], "hi"))[-1]["content"] == "recovered"

    for reply, expected in [
        ((401, {"error": {}}, {}), "API key"),
        ((404, {"error": {}}, {}), "not available"),
        ((429, {"error": {}}, {"retry-after": "600"}), "rate limit"),
        (say(""), "empty reply"),
        ((200, {"unexpected": 1}, {}), "could not read"),
    ]:
        groq.replies = [reply]
        event = list(agent_for(settings, tools).run([], "hi"))[-1]
        assert event["type"] == "error" and expected in event["message"]


def test_missing_key_and_offline(tools):
    no_key = list(agent_for(Settings(), tools).run([], "hi"))
    assert "API key" in no_key[-1]["message"]
    offline = Settings(groq_api_key="k", base_url="http://127.0.0.1:9")
    assert "Could not reach" in list(agent_for(offline, tools).run([], "hi"))[-1]["message"]


def test_keys_are_not_in_repr():
    assert "secret" not in repr(Settings(groq_api_key="secret", tavily_api_key="secret"))


def test_history_trimming_keeps_newest_whole_turns():
    messages = []
    for i in range(10):
        messages += [{"role": "user", "content": f"q{i}" + "x" * 100},
                     {"role": "assistant", "content": f"a{i}", "tools": []}]
    history = build_history(messages, 350)
    assert history[0]["role"] == "user" and history[-1]["content"] == "a9" and len(history) == 6
    assert build_history(messages, 50)[0]["role"] == "user"


def test_history_keeps_tool_context():
    history = build_history([
        {"role": "user", "content": "search"},
        {"role": "assistant", "content": "found", "tools": [{"name": "web_search", "result": "URL1"}]},
    ], 1000)
    assert "URL1" in history[-1]["content"]

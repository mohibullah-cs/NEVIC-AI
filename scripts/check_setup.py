"""Live check of your key, Groq tool calling and web search:  python scripts/check_setup.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nevic.agent import Agent  # noqa: E402
from nevic.config import load_settings  # noqa: E402
from nevic.llm import GroqClient  # noqa: E402
from nevic.tools import load_tools  # noqa: E402


def main() -> int:
    settings = load_settings()
    tools = load_tools()
    if not settings.has_api_key:
        print("[FAIL] GROQ_API_KEY is missing from .env")
        return 1
    print(f"[ OK ] API key found. Model: {settings.model}")
    failures = 0

    agent = Agent(GroqClient(settings), tools)
    events = list(agent.run([], "Use the calculator tool to compute 4827 * 9163."))
    used = [e["name"] for e in events if e["type"] == "tool_result" and e["ok"]]
    if "calculator" in used and events[-1]["type"] == "final":
        print(f"[ OK ] Groq tool calling: {events[-1]['content'][:100]}")
    else:
        failures += 1
        print(f"[FAIL] Groq tool calling: {events[-1]}")

    ok, result = tools.execute("web_search", '{"query": "Python programming language"}')
    if ok and result["results"]:
        print(f"[ OK ] Web search ({result['provider']}): {result['results'][0]['url']}")
    else:
        failures += 1
        print(f"[FAIL] Web search: {result}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

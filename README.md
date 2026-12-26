<img src="web/logo.svg" alt="NEVIC AI" width="312">

# NEVIC AI

**Created by Mohib Ullah** · Personal AI Assistant

A personal AI assistant built with **Python**, **FastAPI**, **Uvicorn** and the **Groq API**, with tool calling written by hand.
The assistant uses a custom Python tool-calling loop. LangChain and LangGraph are not required for this version.

## Features

- Conversational, context-aware chat with saved history
- The model picks tools by itself and can chain several before answering
- Live tool activity (input, output, success or failure) in the chat
- Dark UI with four colour themes: sidebar, chat search, rename and delete, Markdown, code highlighting, copy buttons, mobile layout
- Error handling for bad keys, rate limits, timeouts, malformed tool calls and failing tools

| Tool | What it does |
|---|---|
| `calculator` | Safe math (parses the syntax tree, never `eval`) |
| `web_search` | DuckDuckGo via `ddgs` (no key), or Tavily |
| `current_time`, `days_between` | Time zones and date countdowns |
| `unit_converter` | Length, mass, volume, speed, data, time, temperature |
| `save_note`, `list_notes`, `delete_note` | Notes that persist across chats |
| `text_stats` | Word count and reading time |

## Windows setup

1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/) and tick **Add python.exe to PATH**.
2. Extract the zip to a normal folder (do not run it from inside the zip).
3. Double-click `setup.bat`. It creates `.venv`, installs packages and opens `.env`.
4. Create a free key at [console.groq.com/keys](https://console.groq.com/keys), paste it after `GROQ_API_KEY=` and save.
5. Double-click `run.bat`. NEVIC opens at http://127.0.0.1:5000. FastAPI is served by Uvicorn.

Manual setup (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
notepad .env
.venv\Scripts\python.exe run.py
```

## macOS / Linux

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add your key
python run.py
```

## Check your setup (do this first)

```powershell
.venv\Scripts\python.exe scripts\check_setup.py
```

It makes a real Groq tool call and a real web search, and prints `OK` or `FAIL` for each.

## How tool calling works

```
you ──► agent.py ──► Groq: messages + tool schemas
                      │
          reply has tool_calls? ── no ──► final answer
                      │ yes
          registry.execute() runs your Python function
                      │
          append {"role": "tool", ...} ──► call Groq again
```

Read the code in this order:

1. `nevic/tools/registry.py`: a function becomes a JSON schema, and arguments are validated
2. `nevic/agent.py`: the loop above, limited to `NEVIC_MAX_TOOL_STEPS`
3. `nevic/llm.py`: the raw HTTP request, retries and errors
4. `nevic/memory.py`: saved chats and context trimming
5. `nevic/server.py`: the FastAPI web API, which streams one JSON event per line

## Add your own tool

Create `nevic/tools/dice.py` and restart. It is discovered automatically.

```python
import random
from .registry import ToolError, registry

@registry.tool(
    "Roll a die and return the result.",
    {"sides": {"type": "integer", "description": "Number of sides"}},
    ["sides"],
)
def roll_die(sides: int):
    if sides < 2:
        raise ToolError("A die needs at least 2 sides.")
    return {"result": random.randint(1, sides)}
```

## Settings (`.env`)

| Name | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | | Required |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Any Groq model that supports tools |
| `SEARCH_PROVIDER` | `auto` | `auto`, `duckduckgo` or `tavily` |
| `TAVILY_API_KEY` | | Optional; more reliable search |
| `NEVIC_PORT` | `5000` | Local port |
| `NEVIC_MAX_TOOL_STEPS` | `6` | Tool rounds per message |
| `NEVIC_MAX_HISTORY_CHARS` | `12000` | Past chat sent to the model |

Variables already set in your system environment take priority over `.env`.

## Tests

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

The tests run offline. A local stand-in plays Groq and the search package is replaced,
so they check NEVIC's own logic. Use `check_setup.py` to check the live services.

## Security and limits

- Creator identity: NEVIC AI was created by Mohib Ullah. Groq provides access to the underlying language model; the model identifier in `.env` is a technical backend setting, not the product name.

- The API key stays on the server, is read from `.env` (git-ignored) and is never sent to the browser.
- FastAPI is served locally by Uvicorn. The server checks the `Host` header and accepts JSON-only writes.
  It has **no login or per-user isolation**, so do not expose this version to the public internet or deploy it as a public Render service yet. Public deployment requires authentication, abuse/rate limiting, secure per-user data separation, and a persistent database.
- Replies are sanitised and images are blocked. Web content is untrusted: a malicious page could still
  try to steer the model, including its note tools. Watch the tool cards.
- Chats and notes are stored unencrypted in `data/`. Your messages go to Groq, and search terms go to the search provider.
- Replies appear when complete (tool steps show live); tokens are not streamed.
- Groq's free limits are small. On a rate-limit message, wait and retry, or start a new chat.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Groq rejected your API key" | Re-copy the key into `.env`, save, restart |
| "Model ... is not available" | Set `GROQ_MODEL` to a current model from console.groq.com/docs/models |
| Web search fails | Wait a minute, run `pip install -U ddgs`, or add a Tavily key |
| Port already in use | Set `NEVIC_PORT=5001` in `.env` |

## License

MIT. Bundled front-end libraries are listed in `web/vendor/LICENSES.txt`.

"""Custom tool: current time anywhere, and days between dates."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .registry import ToolError, registry


@registry.tool(
    "Get the current date and time, optionally in an IANA time zone.",
    {"timezone": {"type": "string",
                  "description": "For example Asia/Karachi or Europe/London. Omit for local time."}},
)
def current_time(timezone: str = ""):
    try:
        now = datetime.now(ZoneInfo(timezone)) if timezone else datetime.now().astimezone()
    except Exception:
        raise ToolError(f"Unknown time zone '{timezone}'. Use a name like Asia/Karachi.") from None
    return {"timezone": timezone or "local", "iso": now.isoformat(timespec="seconds"),
            "readable": now.strftime("%A, %d %B %Y, %H:%M")}


@registry.tool(
    "Count the days from one date to another. Use for deadlines and countdowns.",
    {"start": {"type": "string", "description": "YYYY-MM-DD"},
     "end": {"type": "string", "description": "YYYY-MM-DD"}},
    ["start", "end"],
)
def days_between(start: str, end: str):
    try:
        delta = date.fromisoformat(end) - date.fromisoformat(start)
    except ValueError:
        raise ToolError("Dates must be valid and written as YYYY-MM-DD.") from None
    return {"start": start, "end": end, "days": delta.days}

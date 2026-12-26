"""Turns plain Python functions into tools the model can call."""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass
from typing import Any, Callable

log = logging.getLogger(__name__)


class ToolError(Exception):
    """Raise inside a tool to send a readable error back to the model."""


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON Schema of the arguments
    func: Callable[..., Any]

    def schema(self) -> dict:
        return {"type": "function",
                "function": {"name": self.name, "description": self.description,
                             "parameters": self.parameters}}


class ToolRegistry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def tool(self, description: str, properties: dict | None = None,
             required: list[str] | None = None, name: str | None = None):
        """Decorator that registers a function as a tool."""
        def decorate(func):
            tool_name = name or func.__name__
            if tool_name in self._tools:
                raise ValueError(f"Duplicate tool name: {tool_name}")
            parameters = {"type": "object", "properties": properties or {},
                          "required": required or [], "additionalProperties": False}
            self._tools[tool_name] = Tool(tool_name, description, parameters, func)
            return func
        return decorate

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self._tools.values()]

    def describe(self) -> list[dict]:
        return [{"name": t.name, "description": t.description} for t in self._tools.values()]

    def execute(self, name: str, raw_arguments: str) -> tuple[bool, Any]:
        """Run a tool. Never raises: failures come back as (False, {"error": ...})."""
        tool = self._tools.get(name)
        if tool is None:
            return False, {"error": f"Unknown tool '{name}'."}
        try:
            args = json.loads(raw_arguments or "{}")
            if not isinstance(args, dict):
                raise ToolError("Arguments must be a JSON object.")
            return True, tool.func(**self._validate(tool, args))
        except json.JSONDecodeError:
            return False, {"error": "Arguments were not valid JSON."}
        except ToolError as exc:
            return False, {"error": str(exc)}
        except Exception:
            log.exception("Tool %s crashed", name)
            return False, {"error": f"The {name} tool failed unexpectedly."}

    @staticmethod
    def _validate(tool: Tool, args: dict) -> dict:
        """Check arguments against the schema, because models can get them wrong."""
        props = tool.parameters["properties"]
        args = {k: v for k, v in args.items() if v is not None}
        unknown = set(args) - set(props)
        if unknown:
            raise ToolError(f"Unexpected argument(s): {', '.join(sorted(unknown))}")
        missing = [k for k in tool.parameters["required"] if k not in args]
        if missing:
            raise ToolError(f"Missing required argument(s): {', '.join(missing)}")

        for key, value in args.items():
            kind = props[key].get("type")
            if kind == "string" and not isinstance(value, str):
                raise ToolError(f"'{key}' must be a string.")
            if kind in ("number", "integer"):
                try:
                    if isinstance(value, bool):
                        raise ValueError
                    number = float(value)
                    if not math.isfinite(number) or (kind == "integer" and number % 1):
                        raise ValueError
                except (TypeError, ValueError, OverflowError):
                    raise ToolError(f"'{key}' must be a valid {kind}.") from None
                args[key] = int(number) if kind == "integer" else number
            allowed = props[key].get("enum")
            if allowed and args[key] not in allowed:
                raise ToolError(f"'{key}' must be one of: {', '.join(map(str, allowed))}")
        return args


registry = ToolRegistry()

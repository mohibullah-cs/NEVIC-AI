"""FastAPI web server: serves the UI and a small JSON API."""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask

from .agent import Agent
from .config import BASE_DIR, Settings, load_settings
from .llm import GroqClient
from .memory import ConversationStore, build_history
from .tools import load_tools

WEB_DIR = BASE_DIR / "web"
MAX_MESSAGE_CHARS = 8000
MAX_CONTENT_BYTES = 64 * 1024

LOCAL_HOSTS = {"127.0.0.1", "localhost"}
ALLOWED_HOSTS = LOCAL_HOSTS | {"nevic-ai.onrender.com"}

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, client=None) -> FastAPI:
    settings = settings or load_settings()
    tools = load_tools()
    store = ConversationStore(settings.db_path)
    agent = Agent(client or GroqClient(settings), tools, settings.max_tool_steps)

    busy: set[str] = set()
    busy_lock = threading.Lock()

    app = FastAPI(
        title="NEVIC AI",
        docs_url=None,
        redoc_url=None,
    )

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):

        # Allow localhost and the official Render deployment domain.
        hostname = (request.url.hostname or "").lower()

        if hostname not in ALLOWED_HOSTS:
            return JSONResponse(
                {"error": "Forbidden host."},
                status_code=403,
            )

        # JSON-only writes prevent ordinary cross-site form submissions.
        if request.method in ("POST", "PATCH", "DELETE"):
            content_type = (
                request.headers.get("content-type", "")
                .split(";", 1)[0]
                .strip()
                .lower()
            )

            if content_type != "application/json":
                return JSONResponse(
                    {"error": "Content-Type must be application/json."},
                    status_code=415,
                )

        try:
            content_length = int(
                request.headers.get("content-length", "0")
            )
        except ValueError:
            content_length = 0

        if content_length > MAX_CONTENT_BYTES:
            return JSONResponse(
                {"error": "Request is too large."},
                status_code=413,
            )

        response = await call_next(request)

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; "
            "base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'"
        )

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"

        return response

    @app.get("/")
    def index():
        return FileResponse(WEB_DIR / "index.html")

    app.mount(
        "/static",
        StaticFiles(directory=WEB_DIR),
        name="static",
    )

    @app.get("/api/status")
    def status():
        return {
            "has_api_key": settings.has_api_key,
            "model": settings.model,
            "tools": tools.describe(),
        }

    @app.get("/api/conversations")
    def conversations():
        return store.list()

    @app.get("/api/conversations/{cid}")
    def conversation(cid: str):
        if not store.exists(cid):
            return JSONResponse(
                {"error": "Conversation not found."},
                status_code=404,
            )

        return store.messages(cid)

    @app.patch("/api/conversations/{cid}")
    async def rename(cid: str, request: Request):
        try:
            data = await request.json()
        except (ValueError, json.JSONDecodeError):
            data = {}

        title = data.get("title") if isinstance(data, dict) else None

        if not isinstance(title, str) or not title.strip():
            return JSONResponse(
                {"error": "A title is required."},
                status_code=400,
            )

        if not store.rename(cid, title.strip()):
            return JSONResponse(
                {"error": "Not found."},
                status_code=404,
            )

        return {"ok": True}

    @app.delete("/api/conversations/{cid}")
    def delete(cid: str):
        if not store.delete(cid):
            return JSONResponse(
                {"error": "Not found."},
                status_code=404,
            )

        return {"ok": True}

    @app.post("/api/chat")
    async def chat(request: Request):
        try:
            data = await request.json()
        except (ValueError, json.JSONDecodeError):
            data = None

        if not isinstance(data, dict):
            return JSONResponse(
                {"error": "Invalid request."},
                status_code=400,
            )

        message = data.get("message")
        cid = data.get("conversation_id")

        if not isinstance(message, str) or not message.strip():
            return JSONResponse(
                {"error": "Message is empty."},
                status_code=400,
            )

        if len(message) > MAX_MESSAGE_CHARS:
            return JSONResponse(
                {
                    "error": (
                        f"Message is longer than "
                        f"{MAX_MESSAGE_CHARS} characters."
                    )
                },
                status_code=400,
            )

        if cid is not None and (
            not isinstance(cid, str) or not store.exists(cid)
        ):
            return JSONResponse(
                {"error": "Conversation not found."},
                status_code=404,
            )

        message = message.strip()

        if cid:
            with busy_lock:
                if cid in busy:
                    return JSONResponse(
                        {
                            "error": (
                                "This chat is still answering. "
                                "Please wait."
                            )
                        },
                        status_code=409,
                    )

                busy.add(cid)

        def stream():
            """Send one JSON object per line so the UI can show tools live."""

            line = lambda event: json.dumps(event) + "\n"
            used: list[dict] = []

            try:
                history = build_history(
                    store.messages(cid) if cid else [],
                    settings.max_history_chars,
                )

                for event in agent.run(history, message):

                    if event["type"] == "tool_start":
                        used.append({
                            "name": event["name"],
                            "arguments": event["arguments"],
                        })

                    elif event["type"] == "tool_result":
                        used[-1].update(
                            ok=event["ok"],
                            result=event["result"],
                        )

                    elif event["type"] == "final":
                        event["conversation_id"] = store.save_turn(
                            cid,
                            message,
                            event["content"],
                            used,
                        )

                    elif event["type"] == "error" and used:
                        note = (
                            f"⚠️ Tools ran, but the reply failed: "
                            f"{event['message']}"
                        )

                        event["conversation_id"] = store.save_turn(
                            cid,
                            message,
                            note,
                            used,
                        )

                    yield line(event)

            except Exception:
                log.exception("Chat request failed")

                yield line({
                    "type": "error",
                    "message": (
                        "Something went wrong. "
                        "See the terminal log."
                    ),
                })

        return StreamingResponse(
            stream(),
            media_type="application/x-ndjson",
            background=(
                BackgroundTask(busy.discard, cid)
                if cid else None
            ),
        )

    return app

import json

import pytest
from fastapi.testclient import TestClient

from nevic.server import create_app

from .fake_groq import call, say


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings), base_url="http://127.0.0.1")


def chat(client, message, cid=None):
    response = client.post("/api/chat", json={"message": message, "conversation_id": cid})
    events = [json.loads(line) for line in response.text.splitlines()]
    response.close()
    return events


def test_page_assets_and_status(client):
    page = client.get("/")
    assert page.status_code == 200 and "NEVIC AI" in page.text
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    for name in ("app.js", "styles.css", "vendor/marked.min.js",
                 "vendor/purify.min.js", "vendor/highlight.min.js"):
        assert client.get(f"/static/{name}").status_code == 200
    status = client.get("/api/status")
    assert status.json()["has_api_key"] and "test-key" not in status.text
    assert client.get("/static/../.env.example").status_code == 404


def test_chat_history_rename_delete(groq, client):
    groq.replies = [call("calculator", {"expression": "2+3"}), say("5"), say("You asked 2+3")]
    events = chat(client, "What is 2+3?")
    cid = events[-1]["conversation_id"]
    assert chat(client, "What did I ask?", cid)[-1]["type"] == "final"
    assert "What is 2+3?" in json.dumps(groq.requests[-1]["body"]["messages"])

    stored = client.get(f"/api/conversations/{cid}").json()
    assert len(stored) == 4 and stored[1]["tools"][0]["name"] == "calculator"
    assert client.patch(f"/api/conversations/{cid}", json={"title": "Math"}).status_code == 200
    assert client.get("/api/conversations").json()[0]["title"] == "Math"
    assert client.request("DELETE", f"/api/conversations/{cid}", json={}).status_code == 200
    assert client.get(f"/api/conversations/{cid}").status_code == 404


def test_failed_chat_is_not_saved(groq, client):
    groq.replies = [(401, {"error": {}}, {})]
    assert chat(client, "hi")[-1]["type"] == "error"
    assert client.get("/api/conversations").json() == []


def test_failure_after_tool_is_recorded(groq, client):
    groq.replies = [call("save_note", {"text": "n"}), (401, {"error": {}}, {})]
    events = chat(client, "save n")
    assert events[-1]["type"] == "error" and events[-1]["conversation_id"]
    assert len(client.get("/api/conversations").json()) == 1


def test_request_validation(client):
    post = lambda **body: client.post("/api/chat", json=body).status_code
    assert post(message="   ") == 400
    assert post(message=5) == 400
    assert post(message="x" * 9000) == 400
    assert post(message="hi", conversation_id="nope") == 404
    assert post(message="x" * 70000) == 413
    assert client.post("/api/chat", data="message=hi").status_code == 415
    assert client.get("/api/status", headers={"Host": "evil.example"}).status_code == 403

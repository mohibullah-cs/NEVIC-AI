"""A local HTTP stand-in for Groq, used only by tests.

It returns scripted replies so tests run without a key or internet. The client,
agent loop, server and tools around it are the real ones. The app never uses it.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def say(text):
    return {"role": "assistant", "content": text}


def call(name, arguments, call_id="call_1"):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": call_id, "type": "function",
         "function": {"name": name, "arguments": json.dumps(arguments)}}]}


class FakeGroq:
    def __init__(self):
        self.replies = []   # items: a message dict, or (status, body, headers)
        self.requests = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append({"path": self.path, "body": body,
                                      "auth": self.headers["Authorization"]})
                item = fake.replies.pop(0) if fake.replies else say("(no scripted reply)")
                if isinstance(item, tuple):
                    status, payload, headers = item
                else:
                    status, payload, headers = 200, {"choices": [{"message": item}]}, {}
                data = json.dumps(payload).encode()
                self.send_response(status)
                for key, value in {"Content-Type": "application/json",
                                   "Content-Length": str(len(data)), **headers}.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/openai/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

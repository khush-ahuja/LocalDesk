"""A tiny stand-in for the Ollama HTTP API, used only to test the n8n workflow.

It answers POST /api/chat like Ollama does (non-streaming). Requests that carry a
JSON schema in "format" get a keyword-based classification; other requests get a
short draft reply. It says nothing about model quality: the real numbers come
from running the eval against Ollama.

    python tests/stub_ollama.py --port 11434 [--mode normal|garbage|lowconf|bad_draft]
"""

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RULES = [
    ("swollen", "warranty_repair", "urgent"),
    ("smoke", "warranty_repair", "urgent"),
    ("shock", "warranty_repair", "urgent"),
    ("court", "complaint", "urgent"),
    ("charged twice", "billing", "high"),
    ("refund", "refund_return", "normal"),
    ("tracking", "delivery", "normal"),
    ("wifi", "technical_issue", "normal"),
    ("warranty", "warranty_repair", "normal"),
    ("password", "account", "normal"),
]
MODE = "normal"


def classify(text):
    low = text.lower()
    for word, category, priority in RULES:
        if word in low:
            return category, priority
    return "product_question", "low"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/tags":
            self._send(200, {"models": [{"name": "stub:latest"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/api/chat":
            self._send(404, {"error": "not found"})
            return
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        user = next((m["content"] for m in req.get("messages", []) if m["role"] == "user"), "")
        if req.get("format"):
            if MODE == "garbage":
                content = "Sure! The category is billing."
            else:
                category, priority = classify(user)
                content = json.dumps({
                    "category": category,
                    "priority": priority,
                    "summary": "Customer request about " + category.replace("_", " ") + ".",
                    "confidence": 0.4 if MODE == "lowconf" else 0.9,
                })
        elif MODE == "bad_draft":
            content = "We will refund Rs 4999 to your account today."
        else:
            content = "Thanks for reaching out. Could you share your order number so we can check this?"
        self._send(200, {
            "model": req.get("model", "stub"),
            "message": {"role": "assistant", "content": content},
            "done": True,
        })


def main():
    global MODE
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=11434)
    ap.add_argument("--mode", default="normal", choices=["normal", "garbage", "lowconf", "bad_draft"])
    args = ap.parse_args()
    MODE = args.mode
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()

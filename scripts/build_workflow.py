"""Build workflows/ticket-triage.json from the Code node sources in workflows/src/.

Keeping the JavaScript in separate files lets it be unit-tested; this script
inlines it into the n8n workflow JSON. Run after editing anything in src/:

    python scripts/build_workflow.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "workflows" / "src"
OUT = ROOT / "workflows" / "ticket-triage.json"


def code_node(name, file, x):
    return {
        "parameters": {"mode": "runOnceForEachItem", "jsCode": (SRC / file).read_text()},
        "id": f"node-{name.lower().replace(' ', '-')}",
        "name": name,
        "type": "n8n-nodes-base.code",
        "typeVersion": 2,
        "position": [x, 300],
    }


def ollama_node(name, body_field, x):
    return {
        "parameters": {
            "method": "POST",
            "url": "={{ $json.ollama_url }}/api/chat",
            "sendBody": True,
            "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify($json." + body_field + ") }}",
            "options": {"timeout": 180000},
        },
        "id": f"node-{name.lower().replace(' ', '-')}",
        "name": name,
        "type": "n8n-nodes-base.httpRequest",
        "typeVersion": 4.2,
        "position": [x, 300],
        "onError": "continueRegularOutput",
    }


def build():
    nodes = [
        {
            "parameters": {
                "httpMethod": "POST",
                "path": "triage",
                "responseMode": "responseNode",
                "options": {},
            },
            "id": "node-webhook",
            "name": "Ticket in",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 2,
            "position": [0, 300],
            "webhookId": "5f0c7d2e-4b8a-4f61-9d3e-2a6b1c0d9e11",
        },
        code_node("Prepare", "prepare.js", 220),
        ollama_node("Classify (Ollama)", "classify_request", 440),
        code_node("Validate", "validate.js", 660),
        ollama_node("Draft reply (Ollama)", "draft_request", 880),
        code_node("Assemble", "assemble.js", 1100),
        {
            "parameters": {"respondWith": "firstIncomingItem", "options": {}},
            "id": "node-respond",
            "name": "Triage result",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [1320, 300],
        },
    ]
    order = [n["name"] for n in nodes]
    connections = {
        a: {"main": [[{"node": b, "type": "main", "index": 0}]]} for a, b in zip(order, order[1:], strict=False)
    }
    workflow = {
        "name": "LocalDesk - ticket triage",
        "id": "localdeskTriage01",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1"},
        "active": False,
        "pinData": {},
    }
    OUT.write_text(json.dumps(workflow, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(nodes)} nodes)")


if __name__ == "__main__":
    build()

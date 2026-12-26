#!/bin/sh
# End-to-end check of the n8n workflow against the stub Ollama API (no model
# needed). Requires the `n8n` CLI on PATH (Node 24+). Starts the stub and n8n,
# sends tickets through the real webhook, and checks each guardrail.
set -e
cd "$(dirname "$0")/.."
export N8N_USER_FOLDER="${N8N_USER_FOLDER:-$(mktemp -d)}"
export N8N_DIAGNOSTICS_ENABLED=false N8N_BLOCK_ENV_ACCESS_IN_NODE=false N8N_LISTEN_ADDRESS=0.0.0.0
export OLLAMA_URL=http://127.0.0.1:11434 OLLAMA_MODEL=stub:latest
URL=http://localhost:5678/webhook/triage

python scripts/build_workflow.py
sh workflows/import.sh >/dev/null
n8n start >/tmp/localdesk-n8n.log 2>&1 &
N8N_PID=$!
trap 'kill $N8N_PID $STUB_PID 2>/dev/null || true' EXIT
until curl -s http://localhost:5678/healthz | grep -q ok; do sleep 2; done
sleep 3

field() { python -c "import json,sys; print(json.load(sys.stdin)$1)"; }
post() { curl -s -X POST "$URL" -H 'Content-Type: application/json' -d "$1"; }
stub() {
  [ -n "$STUB_PID" ] && kill "$STUB_PID" 2>/dev/null || true
  python tests/stub_ollama.py --mode "$1" & STUB_PID=$!
  sleep 1
}
check() { [ "$2" = "$3" ] && echo "ok   $1" || { echo "FAIL $1: expected $3, got $2"; exit 1; }; }

T='{"id":"e","subject":"Refund","body":"Where is my refund?"}'
stub normal
check "routine ticket is auto-ready" "$(post "$T" | field "['needs_human']")" "False"
check "request can choose the model" "$(post '{"body":"hi","model":"llama3.2:3b"}' | field "['model']")" "llama3.2:3b"
check "safety ticket goes to a person" "$(post '{"body":"My power bank is swollen"}' | field "['needs_human']")" "True"
check "empty ticket is flagged" "$(post '{}' | field "['reasons'][0]")" "ticket needs a subject or body"
stub garbage
check "invalid model JSON falls back" "$(post "$T" | field "['category']")" "other"
stub lowconf
check "low confidence goes to a person" "$(post "$T" | field "['needs_human']")" "True"
stub bad_draft
check "money promise in draft is flagged" "$(post "$T" | field "['reasons'][0]")" "draft mentions an amount of money"
kill "$STUB_PID"; STUB_PID=
check "Ollama down still answers" "$(post "$T" | field "['classification_ok']")" "False"
echo "all end-to-end checks passed"

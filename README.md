# LocalDesk

[![tests](https://github.com/khush-ahuja/LocalDesk/actions/workflows/tests.yml/badge.svg)](https://github.com/khush-ahuja/LocalDesk/actions/workflows/tests.yml)

A self-hosted support-ticket triage workflow: **n8n** orchestrates, a local model in **Ollama** classifies the ticket and drafts a reply, and plain code decides whether a person has to look at it. One `docker compose up`, no API keys, and no ticket text leaves the machine.

```
POST /webhook/triage
   │
   ▼
Prepare ──► Classify (Ollama, JSON schema) ──► Validate ──► Draft reply (Ollama) ──► Assemble ──► response
            category · priority · confidence    schema check,      grounded in one       checks the draft,
                                                 routing rules,     policy snippet        sets needs_human
                                                 policy lookup
```

Example response:

```json
{
  "category": "warranty_repair",
  "priority": "urgent",
  "summary": "Power bank swelling and overheating while charging.",
  "confidence": 0.93,
  "needs_human": true,
  "reasons": ["urgent priority"],
  "draft_reply": "...",
  "model": "qwen2.5:3b",
  "latency_ms": 2140
}
```

## What the code decides, not the model

The model only proposes a category, a priority and a draft. Code then enforces the rules, so a confused model degrades to "send it to a person" rather than to a wrong answer:

| Check | Effect |
|---|---|
| Output is not valid JSON, or has an unknown category or priority | Falls back to `other` and goes to a person |
| Confidence below 0.6 | Goes to a person |
| `urgent` priority (smoke, swelling battery, shock, legal threat) | Goes to a person |
| Category `complaint` or `other` | Always goes to a person |
| Draft mentions an amount of money, or promises a refund or replacement | Flagged and goes to a person |
| Ollama is down or times out | Still returns a response, flagged for a person |

The draft is grounded in a single policy snippet for the predicted category (`KNOWLEDGE_BASE` in [`validate.js`](workflows/src/validate.js)) and told not to promise anything the policy does not state.

## Run it

```bash
git clone https://github.com/khush-ahuja/LocalDesk.git && cd LocalDesk
docker compose up -d          # first start pulls qwen2.5:3b (about 2 GB)
curl -X POST http://localhost:5678/webhook/triage \
  -H 'Content-Type: application/json' \
  -d '{"subject": "Charged twice", "body": "Two debits for one order."}'
```

- Use another model with `OLLAMA_MODEL=llama3.2:3b docker compose up -d`, or per request with a `"model"` field.
- The n8n editor is at http://localhost:5678 to inspect or change the workflow. Ports are bound to `127.0.0.1` only.
- On start, `n8n-import` loads [`workflows/ticket-triage.json`](workflows/ticket-triage.json) and publishes it, so the webhook is live without any clicking.

## Evaluate it

[`eval/tickets.jsonl`](eval/tickets.jsonl) holds 40 hand-labelled tickets across the 9 categories: 32 in English and 8 in Hinglish, 7 of which must reach a person (safety risks, legal threats, angry complaints). Some mix two issues on purpose.

```bash
python eval/run_eval.py --runs 3                 # against the running stack
python eval/run_eval.py --model llama3.2:3b      # compare another model
```

It reports category accuracy with a bootstrap 95% CI over tickets, how often the model's output passed validation, the share of must-escalate tickets that reached a person, how many routine tickets were sent to a person anyway, tickets whose answer changed between runs, and p50/p95 latency. [`run_eval_colab.ipynb`](run_eval_colab.ipynb) runs the whole stack plus the eval on a free Colab GPU.

## Tests

```bash
node --test tests/*.test.js      # 11 unit tests for the Code node logic
pytest -q tests/test_eval.py      # 4 tests for the eval scoring
sh tests/e2e.sh                   # 8 end-to-end checks through a real n8n
```

`tests/e2e.sh` starts n8n, imports the workflow and sends tickets through the actual webhook against [`tests/stub_ollama.py`](tests/stub_ollama.py), a stand-in for the Ollama API that can return invalid JSON, low confidence or a draft that promises money. It checks every guardrail in the table above without needing a model.

## Layout

```
workflows/src/*.js           Code node logic (unit-tested)
scripts/build_workflow.py    inlines src/ into workflows/ticket-triage.json
workflows/import.sh          import + publish, used by docker compose
eval/                        labelled tickets and the scoring script
tests/                       unit tests, eval tests, stub Ollama, e2e script
```

The store and its policies are fictional. MIT licence.

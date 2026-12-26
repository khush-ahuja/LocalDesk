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
| `urgent` priority | Goes to a person |
| Ticket mentions smoke, fire, a shock, a swollen battery or a legal threat | Goes to a person, whatever the model says |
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

It reports category accuracy with a bootstrap 95% CI over tickets, how often the model's output passed validation, the share of must-escalate tickets that reached a person, how many routine tickets were sent to a person anyway, tickets whose answer changed between runs, and p50/p95 latency. [`run_eval_colab.ipynb`](run_eval_colab.ipynb) runs the whole stack plus the eval on a Colab T4 GPU.

## Results

Three local models through the full stack (n8n webhook, two Ollama calls each, all checks), on a Colab T4 GPU, 40 tickets × 3 runs. Logs and summaries are in [`eval/results/`](eval/results/).

| Model | Category accuracy (95% CI) | Must-escalate tickets that reached a person (of 7) | Auto-ready but wrong category | Latency p50 |
|---|---|---|---|---|
| qwen2.5:3b | 75.0% (62.5–87.5%) | 6 (85.7%) | 12.5% | 1.35 s |
| llama3.2:3b | 75.0% (60.0–87.5%) | 4 (57.1%) | 25.0% | 2.30 s |
| qwen2.5:7b | 75.0% (60.0–87.5%) | 5 (71.4%) | 17.5% | 3.41 s |

All three returned schema-valid JSON on every request. No ticket changed category between runs, which is expected: classification runs at temperature 0, so the 3 runs check that the stack is repeatable and do not add statistical evidence. The sample is 40 tickets, 7 of them must-escalate, so the escalation column moves 14 points per ticket.

What the averages hide:

- **Same accuracy, different risk.** llama3.2:3b never used the `urgent` priority. It marked a swollen power bank, smoke from an iron and an electric shock as `high`, so all three went out as auto-ready drafts.
- **The confidence threshold never fired.** No model reported a confidence below 0.6 on any of the 360 requests, including the ones it got wrong. A model's self-reported confidence is not a safety signal here.
- **The 7B model bought nothing on this set.** Same accuracy as the 3B models at about 2.5x the latency of qwen2.5:3b.
- **The common mistake is a boundary, not noise.** Every model sent some warranty claims ("screen flickering after 3 months") to `technical_issue`.
- **Drafts commit too early.** The draft check flagged 11 drafts across 4 tickets (qwen2.5:3b and 7b) that said "we will refund". The store's policy does allow those refunds, but only after verification or inspection, so an automatic reply should not commit to one. The check is deliberately blunt: it flags any such promise, including ones a person would approve.

**Fix: let code, not the model, decide safety.** After these results, a rule in [`validate.js`](workflows/src/validate.js) now sends any ticket mentioning smoke, fire, sparks, a shock, a swollen or overheating battery, or a legal threat (English and common Hinglish) to a person, whatever priority the model picks. Recomputed on the same logs with [`eval/rescore_with_rule.js`](eval/rescore_with_rule.js), must-escalate tickets that reach a person go from 57.1% to 100% for llama3.2:3b and from 71.4% to 85.7% for qwen2.5:7b, and stay at 85.7% for qwen2.5:3b. Their remaining miss is an angry Hinglish complaint they read as a technical issue. The rule matched no routine ticket. It was written after seeing this eval and checked on the same 40 tickets, so treat it as a fix, not an independent measurement.

## Tests

```bash
node --test tests/*.test.js      # 12 unit tests for the Code node logic
pytest -q tests/test_eval.py      # 5 tests for the eval scoring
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

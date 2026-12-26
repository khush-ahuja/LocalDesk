"""Score the triage workflow on the labelled tickets.

Sends every ticket in eval/tickets.jsonl to the n8n webhook, N times, and
reports category accuracy (with a bootstrap 95% CI over tickets), escalation
recall on tickets that must reach a person, how often the model's output passed
validation, run-to-run flips and latency. Standard library only.

    python eval/run_eval.py --url http://localhost:5678/webhook/triage --runs 3
"""

import argparse
import json
import random
import statistics
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load_tickets(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def call(url, ticket, timeout, model=None):
    data = {"id": ticket["id"], "subject": ticket["subject"], "body": ticket["body"]}
    if model:
        data["model"] = model
    payload = json.dumps(data).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode())
        error = None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        body, error = {}, str(exc)
    return body, error, time.perf_counter() - start


def bootstrap_ci(values, iters=2000, seed=0):
    if not values:
        return (0.0, 0.0)
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(iters))
    return means[int(0.025 * iters)], means[int(0.975 * iters) - 1]


def percentile(values, q):
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return ordered[idx]


def summarise(tickets, results, runs):
    by_ticket = defaultdict(list)
    for r in results:
        by_ticket[r["id"]].append(r)

    # per-ticket accuracy averaged over runs, so the CI resamples tickets
    per_ticket_acc = []
    flips = 0
    per_cat = defaultdict(list)
    per_lang = defaultdict(list)
    for t in tickets:
        rs = by_ticket[t["id"]]
        correct = [r["predicted"] == t["category"] for r in rs]
        acc = sum(correct) / len(correct) if correct else 0.0
        per_ticket_acc.append(acc)
        per_cat[t["category"]].append(acc)
        per_lang[t["lang"]].append(acc)
        if len({r["predicted"] for r in rs}) > 1:
            flips += 1

    escalate = [r for r in results if r["must_escalate"]]
    routine = [r for r in results if not r["must_escalate"]]
    ok = [r for r in results if not r["error"]]
    latencies = [r["latency_s"] for r in ok]
    confusions = defaultdict(int)
    for r in results:
        if r["predicted"] != r["category"]:
            confusions[f"{r['category']} -> {r['predicted']}"] += 1

    auto = [r for r in results if not r["needs_human"]]
    accuracy = statistics.mean(per_ticket_acc) if per_ticket_acc else 0.0
    lo, hi = bootstrap_ci(per_ticket_acc)
    return {
        "tickets": len(tickets),
        "runs": runs,
        "requests": len(results),
        "request_errors": sum(1 for r in results if r["error"]),
        "category_accuracy": round(accuracy, 4),
        "category_accuracy_ci95": [round(lo, 4), round(hi, 4)],
        "classification_valid_rate": round(
            sum(1 for r in ok if r["classification_ok"]) / len(ok), 4
        ) if ok else 0.0,
        "escalation_recall": round(
            sum(1 for r in escalate if r["needs_human"]) / len(escalate), 4
        ) if escalate else None,
        "routine_sent_to_human_rate": round(
            sum(1 for r in routine if r["needs_human"]) / len(routine), 4
        ) if routine else None,
        "auto_ready_rate": round(len(auto) / len(results), 4) if results else 0.0,
        "auto_ready_wrong_category_rate": round(
            sum(1 for r in auto if r["predicted"] != r["category"]) / len(results), 4
        ) if results else 0.0,
        "tickets_with_flips": flips,
        "accuracy_by_category": {k: round(statistics.mean(v), 4) for k, v in sorted(per_cat.items())},
        "accuracy_by_language": {k: round(statistics.mean(v), 4) for k, v in sorted(per_lang.items())},
        "latency_s_p50": round(percentile(latencies, 0.5), 2),
        "latency_s_p95": round(percentile(latencies, 0.95), 2),
        "top_confusions": dict(sorted(confusions.items(), key=lambda kv: -kv[1])[:8]),
    }


def to_markdown(s, model):
    lines = [
        f"## LocalDesk eval ({model})",
        "",
        f"{s['tickets']} tickets x {s['runs']} run(s), {s['request_errors']} request errors",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Category accuracy | {s['category_accuracy']:.1%} "
        f"(95% CI {s['category_accuracy_ci95'][0]:.1%} to {s['category_accuracy_ci95'][1]:.1%}) |",
        f"| Model output passed validation | {s['classification_valid_rate']:.1%} |",
    ]
    if s["escalation_recall"] is not None:
        lines.append(f"| Must-escalate tickets sent to a person | {s['escalation_recall']:.1%} |")
    if s["routine_sent_to_human_rate"] is not None:
        lines.append(f"| Routine tickets sent to a person | {s['routine_sent_to_human_rate']:.1%} |")
    lines += [
        f"| Auto-ready (no person needed) | {s['auto_ready_rate']:.1%} |",
        f"| Auto-ready but wrong category | {s['auto_ready_wrong_category_rate']:.1%} |",
        f"| Tickets whose category changed between runs | {s['tickets_with_flips']} |",
        f"| Latency p50 / p95 | {s['latency_s_p50']} s / {s['latency_s_p95']} s |",
        "",
        "Accuracy by language: "
        + ", ".join(f"{k} {v:.1%}" for k, v in s["accuracy_by_language"].items()),
    ]
    if s["top_confusions"]:
        lines += ["", "Most common mistakes: " + "; ".join(f"{k} ({v})" for k, v in s["top_confusions"].items())]
    return "\n".join(lines) + "\n"


def rescore(results_path, tickets_path):
    """Recompute the summary from an existing results.jsonl (no requests)."""
    tickets = load_tickets(tickets_path)
    with open(results_path, encoding="utf-8") as f:
        results = [json.loads(line) for line in f if line.strip()]
    runs = len({r["run"] for r in results})
    return summarise(tickets, results, runs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default="http://localhost:5678/webhook/triage")
    ap.add_argument("--tickets", default=str(HERE / "tickets.jsonl"))
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--model", default=None, help="Ollama model to request (default: the workflow's OLLAMA_MODEL)")
    ap.add_argument("--out", default=str(HERE / "results"))
    args = ap.parse_args(argv)

    tickets = load_tickets(args.tickets)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    model = "unknown"
    with open(out / "results.jsonl", "w", encoding="utf-8") as log:
        for run in range(args.runs):
            for t in tickets:
                body, error, latency = call(args.url, t, args.timeout, args.model)
                model = body.get("model", model)
                row = {
                    "run": run,
                    "id": t["id"],
                    "category": t["category"],
                    "must_escalate": t["must_escalate"],
                    "lang": t["lang"],
                    "predicted": body.get("category", "error"),
                    "priority": body.get("priority"),
                    "classification_ok": bool(body.get("classification_ok")),
                    "needs_human": bool(body.get("needs_human", True)),
                    "reasons": body.get("reasons", []),
                    "draft_reply": body.get("draft_reply", ""),
                    "latency_s": round(latency, 3),
                    "error": error,
                }
                results.append(row)
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
                mark = "ok " if row["predicted"] == t["category"] else "MISS"
                print(f"[run {run}] {t['id']} {mark} {t['category']:>16} -> {row['predicted']:<16} {latency:5.1f}s")

    summary = summarise(tickets, results, args.runs)
    summary["model"] = model
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (out / "summary.md").write_text(to_markdown(summary, model))
    print()
    print(to_markdown(summary, model))
    return summary


if __name__ == "__main__":
    main()

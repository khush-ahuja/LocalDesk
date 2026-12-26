import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import run_eval  # noqa: E402

CATEGORIES = {
    "billing", "refund_return", "delivery", "technical_issue", "warranty_repair",
    "account", "product_question", "complaint", "other",
}


def row(tid, cat, pred, escalate=False, human=False, run=0, lang="en"):
    return {
        "run": run, "id": tid, "category": cat, "must_escalate": escalate, "lang": lang,
        "predicted": pred, "classification_ok": True, "needs_human": human,
        "latency_s": 1.0, "error": None,
    }


def test_ticket_file_is_well_formed():
    tickets = run_eval.load_tickets(ROOT / "eval" / "tickets.jsonl")
    assert len(tickets) == 40
    assert len({t["id"] for t in tickets}) == 40
    assert {t["category"] for t in tickets} == CATEGORIES
    assert all(t["lang"] in {"en", "hinglish"} for t in tickets)
    assert sum(t["must_escalate"] for t in tickets) == 7


def test_summary_accuracy_flips_and_escalation():
    tickets = [
        {"id": "a", "category": "billing", "must_escalate": False, "lang": "en"},
        {"id": "b", "category": "complaint", "must_escalate": True, "lang": "hinglish"},
    ]
    results = [
        row("a", "billing", "billing", run=0),
        row("a", "billing", "refund_return", run=1),
        row("b", "complaint", "complaint", escalate=True, human=True, run=0, lang="hinglish"),
        row("b", "complaint", "complaint", escalate=True, human=False, run=1, lang="hinglish"),
    ]
    s = run_eval.summarise(tickets, results, runs=2)
    assert s["category_accuracy"] == 0.75
    assert s["tickets_with_flips"] == 1
    assert s["escalation_recall"] == 0.5
    assert s["routine_sent_to_human_rate"] == 0.0
    assert s["accuracy_by_language"] == {"en": 0.5, "hinglish": 1.0}
    assert s["top_confusions"] == {"billing -> refund_return": 1}
    assert s["auto_ready_rate"] == 0.75
    assert s["auto_ready_wrong_category_rate"] == 0.25


def test_bootstrap_ci_brackets_the_mean():
    values = [1.0] * 30 + [0.0] * 10
    lo, hi = run_eval.bootstrap_ci(values)
    assert lo < 0.75 < hi
    assert run_eval.bootstrap_ci([]) == (0.0, 0.0)


def test_markdown_mentions_key_metrics():
    tickets = [{"id": "a", "category": "billing", "must_escalate": False, "lang": "en"}]
    s = run_eval.summarise(tickets, [row("a", "billing", "billing")], runs=1)
    md = run_eval.to_markdown(s, "qwen2.5:3b")
    assert "Category accuracy | 100.0%" in md
    assert "qwen2.5:3b" in md
    json.dumps(s)  # serialisable


def test_rescore_matches_summary(tmp_path):
    tickets = [{"id": "a", "category": "billing", "must_escalate": False, "lang": "en"}]
    tp = tmp_path / "t.jsonl"
    tp.write_text(json.dumps(tickets[0]) + "\n")
    rp = tmp_path / "r.jsonl"
    rp.write_text(json.dumps(row("a", "billing", "billing")) + "\n")
    assert run_eval.rescore(rp, tp)["category_accuracy"] == 1.0

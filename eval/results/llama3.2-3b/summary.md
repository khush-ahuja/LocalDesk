## LocalDesk eval (llama3.2:3b)

40 tickets x 3 run(s), 0 request errors

| Metric | Value |
|---|---|
| Category accuracy | 75.0% (95% CI 60.0% to 87.5%) |
| Model output passed validation | 100.0% |
| Must-escalate tickets sent to a person | 57.1% |
| Routine tickets sent to a person | 0.0% |
| Auto-ready (no person needed) | 90.0% |
| Auto-ready but wrong category | 25.0% |
| Tickets whose category changed between runs | 0 |
| Latency p50 / p95 | 2.3 s / 2.96 s |

Accuracy by language: en 75.0%, hinglish 75.0%

Most common mistakes: warranty_repair -> technical_issue (15); refund_return -> product_question (6); account -> technical_issue (3); other -> product_question (3); other -> account (3)

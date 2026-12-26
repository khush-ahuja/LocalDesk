## LocalDesk eval (qwen2.5:7b)

40 tickets x 3 run(s), 0 request errors

| Metric | Value |
|---|---|
| Category accuracy | 75.0% (95% CI 60.0% to 87.5%) |
| Model output passed validation | 100.0% |
| Must-escalate tickets sent to a person | 71.4% |
| Routine tickets sent to a person | 6.1% |
| Auto-ready (no person needed) | 82.5% |
| Auto-ready but wrong category | 17.5% |
| Tickets whose category changed between runs | 0 |
| Latency p50 / p95 | 3.41 s / 4.39 s |

Accuracy by language: en 71.9%, hinglish 87.5%

Most common mistakes: warranty_repair -> technical_issue (9); other -> account (6); complaint -> refund_return (3); complaint -> technical_issue (3); product_question -> billing (3); billing -> refund_return (3); refund_return -> technical_issue (3)

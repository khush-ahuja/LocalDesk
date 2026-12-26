## LocalDesk eval (qwen2.5:3b)

40 tickets x 3 run(s), 0 request errors

| Metric | Value |
|---|---|
| Category accuracy | 75.0% (95% CI 62.5% to 87.5%) |
| Model output passed validation | 100.0% |
| Must-escalate tickets sent to a person | 85.7% |
| Routine tickets sent to a person | 15.2% |
| Auto-ready (no person needed) | 72.5% |
| Auto-ready but wrong category | 12.5% |
| Tickets whose category changed between runs | 0 |
| Latency p50 / p95 | 1.35 s / 1.69 s |

Accuracy by language: en 71.9%, hinglish 87.5%

Most common mistakes: warranty_repair -> technical_issue (12); complaint -> delivery (3); complaint -> refund_return (3); complaint -> technical_issue (3); other -> technical_issue (3); product_question -> billing (3); refund_return -> technical_issue (3)

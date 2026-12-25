# Twiggy Genie — sample-intent evaluation

Run: 2026-12-25T14:23:03.591229+00:00 | Mode: llm | Model: gemini-3.5-flash-lite

- Official cases: **2/6 (33.33%)**
- Constraint violations: **0** across 0 cases
- Mean MCP tool calls: **4.83** (attempts, including failures)
- Mean end-to-end latency: **39437 ms**
- Provider calls: 18; input/output tokens: 49605/699; missing usage records: 1
- Estimated model cost: **unavailable (missing usage or rates)**
- Input/output rates (USD per million; if supplied): None

Latency includes fresh account setup, chat, MCP, controlled follow-ups and independent REST checks. Cost excludes infrastructure. A demo run is not an LLM benchmark.

| ID | Result | MCP calls | Latency (ms) | Reason | Violations |
|---|---|---:|---:|---|---|
| 5 | FAIL | 1 | 14672 | named dish absent from open city catalogue | — |
| 6 | FAIL | 1 | 15084 | named restaurant absent from open city catalogue | — |
| 8 | PASS | 7 | 51483 | confirmed matching persisted order | — |
| 15 | FAIL | 1 | 13898 | named dish absent from open city catalogue | — |
| 16 | PASS | 7 | 58958 | confirmed matching persisted order | — |
| 20 | FAIL | 12 | 82528 | no compatible dessert within explicit cap | — |
| X1 | PASS | 7 | 51311 | confirmed matching persisted order | — |
| X2 | PASS | 6 | 41968 | confirmed matching persisted order | — |
| X3 | PASS | 6 | 41283 | confirmed matching persisted order | — |

X IDs are supplemental adversarial cases and are excluded from official-case aggregates.
A failed case can be a safe refusal when the supplied request is impossible; it is not counted as a completed order.

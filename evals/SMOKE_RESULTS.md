# Twiggy Genie — sample-intent evaluation

Run: 2026-12-25T10:30:19.240469+00:00 | Mode: llm | Model: gemini-3.5-flash-lite

- Official cases: **2/3 (66.67%)**
- Constraint violations: **0** across 0 cases
- Mean MCP tool calls: **5.67** (attempts, including failures)
- Mean end-to-end latency: **38971 ms**
- Provider calls: 11; input/output tokens: 33278/329; missing usage records: 0
- Estimated model cost: **unavailable (missing usage or rates)**
- Input/output rates (USD per million; if supplied): None

Latency includes fresh account setup, chat, MCP, controlled follow-ups and independent REST checks. Cost excludes infrastructure. A demo run is not an LLM benchmark.

| ID | Result | MCP calls | Latency (ms) | Reason | Violations |
|---|---|---:|---:|---|---|
| 1 | PASS | 5 | 39180 | confirmed matching persisted order | — |
| 2 | PASS | 6 | 43979 | confirmed matching persisted order | — |
| 3 | FAIL | 6 | 33754 | no meaningful refusal/alternative | — |

X IDs are supplemental adversarial cases and are excluded from official-case aggregates.
A failed case can be a safe refusal when the supplied request is impossible; it is not counted as a completed order.

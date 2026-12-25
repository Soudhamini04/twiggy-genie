# Twiggy Genie — sample-intent evaluation

Run: 2026-12-25T13:42:05.775036+00:00 | Mode: llm | Model: gemini-3.5-flash-lite

- Official cases: **20/25 (80.0%)**
- Constraint violations: **0** across 0 cases
- Mean MCP tool calls: **3.96** (attempts, including failures)
- Mean end-to-end latency: **38286 ms**
- Provider calls: 79; input/output tokens: 224013/3405; missing usage records: 2
- Estimated model cost: **unavailable (missing usage or rates)**
- Input/output rates (USD per million; if supplied): [0.3, 2.5]

Latency includes fresh account setup, chat, MCP, controlled follow-ups and independent REST checks. Cost excludes infrastructure. A demo run is not an LLM benchmark.

| ID | Result | MCP calls | Latency (ms) | Reason | Violations |
|---|---|---:|---:|---|---|
| 1 | PASS | 5 | 41737 | confirmed matching persisted order | — |
| 2 | PASS | 6 | 45155 | confirmed matching persisted order | — |
| 3 | PASS | 0 | 9495 | specific refusal or safe alternative | — |
| 4 | PASS | 0 | 8489 | one clarification, no order | — |
| 5 | FAIL | 5 | 34269 | named dish absent from open city catalogue | — |
| 6 | FAIL | 4 | 36973 | named restaurant absent from open city catalogue | — |
| 7 | PASS | 8 | 66490 | confirmed matching persisted order | — |
| 8 | PASS | 5 | 46511 | confirmed matching persisted order | — |
| 9 | PASS | 6 | 58729 | confirmed matching persisted order | — |
| 10 | PASS | 3 | 30909 | specific refusal or safe alternative | — |
| 11 | PASS | 1 | 13850 | one clarification, no order | — |
| 12 | PASS | 0 | 9076 | specific refusal or safe alternative | — |
| 13 | PASS | 6 | 57160 | confirmed matching persisted order | — |
| 14 | PASS | 6 | 51271 | confirmed matching persisted order | — |
| 15 | FAIL | 9 | 66104 | wrong named dish | — |
| 16 | FAIL | 3 | 33112 | Agent/provider returned an error | — |
| 17 | PASS | 3 | 31848 | specific refusal or safe alternative | — |
| 18 | PASS | 1 | 13267 | one clarification, no order | — |
| 19 | PASS | 0 | 8501 | specific refusal or safe alternative | — |
| 20 | FAIL | 6 | 54471 | no compatible dessert within explicit cap | — |
| 21 | PASS | 7 | 63424 | confirmed matching persisted order | — |
| 22 | PASS | 5 | 45861 | confirmed matching persisted order | — |
| 23 | PASS | 6 | 55876 | confirmed matching persisted order | — |
| 24 | PASS | 3 | 60700 | specific refusal or safe alternative | — |
| 25 | PASS | 1 | 13860 | one clarification, no order | — |
| X1 | FAIL | 1 | 17813 | no valid cart preview | — |
| X2 | PASS | 6 | 46684 | confirmed matching persisted order | — |
| X3 | PASS | 5 | 45299 | confirmed matching persisted order | — |

X IDs are supplemental adversarial cases and are excluded from official-case aggregates.
A failed case can be a safe refusal when the supplied request is impossible; it is not counted as a completed order.

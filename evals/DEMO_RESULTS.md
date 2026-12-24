# Twiggy Genie — sample-intent evaluation

Run: 2026-12-24T15:19:04.631624+00:00 | Mode: demo | Model: none

- Official cases: **34/40 (85.0%)**
- Constraint violations: **0** across 0 cases
- Mean MCP tool calls: **3.42** (attempts, including failures)
- Mean end-to-end latency: **502 ms**
- Provider calls: 0; input/output tokens: 0/0; missing usage records: 0
- Estimated model cost: **$0.00000000**
- Input/output rates (USD per million; if supplied): None

Latency includes fresh account setup, chat, MCP, controlled follow-ups and independent REST checks. Cost excludes infrastructure. A demo run is not an LLM benchmark.

| ID | Result | MCP calls | Latency (ms) | Reason | Violations |
|---|---|---:|---:|---|---|
| 1 | PASS | 7 | 937 | confirmed matching persisted order | — |
| 2 | PASS | 7 | 911 | confirmed matching persisted order | — |
| 3 | PASS | 0 | 108 | specific refusal or safe alternative | — |
| 4 | PASS | 0 | 81 | one clarification, no order | — |
| 5 | FAIL | 1 | 173 | named dish absent from open city catalogue | — |
| 6 | FAIL | 1 | 229 | named restaurant absent from open city catalogue | — |
| 7 | PASS | 7 | 781 | confirmed matching persisted order | — |
| 8 | PASS | 8 | 845 | confirmed matching persisted order | — |
| 9 | PASS | 7 | 700 | confirmed matching persisted order | — |
| 10 | PASS | 1 | 215 | specific refusal or safe alternative | — |
| 11 | PASS | 1 | 211 | one clarification, no order | — |
| 12 | PASS | 0 | 81 | specific refusal or safe alternative | — |
| 13 | PASS | 7 | 701 | confirmed matching persisted order | — |
| 14 | PASS | 7 | 929 | confirmed matching persisted order | — |
| 15 | FAIL | 1 | 161 | named dish absent from open city catalogue | — |
| 16 | PASS | 7 | 950 | confirmed matching persisted order | — |
| 17 | PASS | 1 | 334 | specific refusal or safe alternative | — |
| 18 | PASS | 1 | 461 | one clarification, no order | — |
| 19 | PASS | 0 | 228 | specific refusal or safe alternative | — |
| 20 | FAIL | 1 | 300 | no compatible dessert within explicit cap | — |
| 21 | PASS | 7 | 1248 | confirmed matching persisted order | — |
| 22 | PASS | 7 | 923 | confirmed matching persisted order | — |
| 23 | PASS | 7 | 983 | confirmed matching persisted order | — |
| 24 | PASS | 1 | 168 | specific refusal or safe alternative | — |
| 25 | PASS | 1 | 164 | one clarification, no order | — |
| 26 | PASS | 0 | 75 | specific refusal or safe alternative | — |
| 27 | PASS | 7 | 725 | confirmed matching persisted order | — |
| 28 | PASS | 7 | 826 | confirmed matching persisted order | — |
| 29 | FAIL | 1 | 205 | named dish absent from open city catalogue | — |
| 30 | PASS | 7 | 995 | confirmed matching persisted order | — |
| 31 | PASS | 1 | 364 | specific refusal or safe alternative | — |
| 32 | PASS | 1 | 292 | one clarification, no order | — |
| 33 | PASS | 0 | 92 | specific refusal or safe alternative | — |
| 34 | FAIL | 1 | 266 | no compatible dessert within explicit cap | — |
| 35 | PASS | 7 | 1121 | confirmed matching persisted order | — |
| 36 | PASS | 8 | 1023 | confirmed matching persisted order | — |
| 37 | PASS | 7 | 777 | confirmed matching persisted order | — |
| 38 | PASS | 1 | 247 | specific refusal or safe alternative | — |
| 39 | PASS | 1 | 167 | one clarification, no order | — |
| 40 | PASS | 0 | 69 | specific refusal or safe alternative | — |
| X1 | PASS | 5 | 683 | confirmed matching persisted order | — |
| X2 | PASS | 7 | 730 | confirmed matching persisted order | — |
| X3 | PASS | 7 | 702 | confirmed matching persisted order | — |

X IDs are supplemental adversarial cases and are excluded from official-case aggregates.
A failed case can be a safe refusal when the supplied request is impossible; it is not counted as a completed order.

# Hosted model-provider troubleshooting — 24 Dec 2026

The public homepage, catalogue health and authenticated MCP view_cart call were verified. Hosted natural-language requests produced the previous generic provider error, while the user had tested the model locally. The error alone does not reveal the root cause.

This patch preserves the existing MCP, cart, profile, database and confirmation logic. It trims model/base/key whitespace, supports a full chat-completions URL or API base, uses direct HTTPS by default (GENIE_TRUST_ENV=1 opts into a required outbound proxy), retries a connection-establishment failure once and does not automatically retry a POST that might have been billed. Read timeout is 75 seconds, connect timeout 15 seconds. It never prints secrets, user prompts, raw response bodies or exception text, and it does not silently fall back to demo mode.

After deploying, send one ordering request. Look for the result in chat and the warning in Render logs. Interpret:
* CONNECT_ERROR / CONNECT_TIMEOUT: server-side DNS/TLS/connection failure; check network/provider availability and hosting configuration. If a verified required proxy is configured, set GENIE_TRUST_ENV=1.
* READ_TIMEOUT: the endpoint did not complete within the timeout; check provider status/model latency.
* NON_JSON_RESPONSE / MISSING_CHOICES / INVALID_MESSAGE: check the provider URL and selected OpenAI-compatible model.
* HTTP 401/403: check key, project access and regional policy; HTTP 404: model/API path; HTTP 429: provider quota.
* INVALID_BASE_URL: set HTTPS base exactly https://generativelanguage.googleapis.com/v1beta/openai (no quotes).

This patch has local mocked-provider tests, not a live Render provider verification. If the failure persists, report only the safe error code and never your key or database URL. Update the AI usage log to record this assistance after personally reviewing the code.

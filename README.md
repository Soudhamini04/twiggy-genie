# Twiggy Genie — Day 5 evaluation and deployment candidate

India AI Open · Round 2 · AI Engineer (Build). This is an in-progress starter, **deployment and live LLM evaluation require verification before submission**. The user must review and understand the code.

## Setup

Requirements: Python 3.11+ (tested on 3.12), Git, internet to download the official v1 dataset and install packages. No Node installation is needed; FastAPI serves the web frontend.

From the project root (Linux/macOS/Git Bash):

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
cp .env.example .env
export PYTHONPATH=backend
python -m scripts.download_dataset
python -m scripts.audit
python -m alembic -c backend/alembic.ini upgrade head
python -m scripts.seed
python -m pytest -q backend/tests
python -m uvicorn app.main:app --reload --port 8000
```

Windows PowerShell: use `py -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, `Copy-Item .env.example .env`, and `$env:PYTHONPATH = "backend"`. Remaining commands are identical.

Visit http://127.0.0.1:8000/ for the Genie web app, http://127.0.0.1:8000/docs for interactive OpenAPI docs, and http://127.0.0.1:8000/api/health for catalogue counts.

For an existing Day 1 project, apply the new migration with the same upgrade command; no reseed is required. See docs/DAY2_GUIDE.md for the endpoint walkthrough.

The JSON input files are deliberately excluded from Git. The downloader checks the v1 archive SHA-256 and extracts just the three JSON files. If you already have the official archive, copy its restaurants.json, dishes.json, intents.json into data/ instead.

## Test token (required competition contract)

```bash
curl -s -X POST http://127.0.0.1:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

The result is exactly `{"token":"..."}`. Each call creates a fresh user, profile, and cart in one transaction. Copy the returned token and use it in the Authorization header.

```bash
curl http://127.0.0.1:8000/api/profile \
  -H 'Authorization: Bearer YOUR_TOKEN'
curl http://127.0.0.1:8000/api/catalog/restaurants/R001/menu \
  -H 'Authorization: Bearer YOUR_TOKEN'
```

Alternatively use Swagger UI: click Authorize, enter the token without adding the Bearer prefix, then try the protected routes.

The same token authenticates the official Streamable HTTP MCP endpoint at `/mcp`. Send `Authorization: Bearer YOUR_TOKEN` on every request. Do not put tokens in Git or screenshots.

Run the official SDK client (server must already be running):

```bash
python -m scripts.mcp_smoke --url http://127.0.0.1:8000 --demo-order
```

This creates a disposable eval account and a simulated order. Omit --demo-order for catalogue discovery only. See [Day 3 guide](docs/DAY3_GUIDE.md) for an MCP Inspector example, tool contracts and walkthrough notes.

For hosted use, set `PUBLIC_BASE_URL` to your actual HTTPS origin for the SDK's allowed-host protection. This implements the required bearer workflow; no OAuth dynamic client registration is exposed.

## Local test login

No shared public password or account is seeded. Create a disposable account with POST /api/auth/signup:

```json
{
  "email": "demo@example.test",
  "password": "local-demo-pass-123",
  "profile": {
    "city": "Bengaluru",
    "address": "Example delivery address",
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 500
  }
}
```

Then POST /api/auth/login with the email and password. Repeated signup of the same email returns 409. Avoid using this sample password for a real account. Both signup and login return a bearer token.

## Development database

SQLite runs locally by default. Set DATABASE_URL in the private .env file to a PostgreSQL URL using the psycopg driver (e.g. `postgresql+psycopg://USER:PASSWORD@HOST/DB?sslmode=require`) and run the migration and seed commands against that database. PostgreSQL is the intended deployment target, but connection and concurrency tests against a real instance have not been done on Day 1.

The seed is idempotent for v1 restaurant/dish IDs. Do not use the seed to mutate live catalogue prices while checkout is running without implementing appropriate versioning.

## Feature status

| Requirement | Day 5 status |
|---|---|
| M1 | Signup/login/logout, profile create/read/update, Argon2, hashed bearer tokens, isolated carts/orders. Responsive web authentication and profile UI implemented; deployment hardening pending. |
| M2 | Filtered search, catalogue/menu, Haversine ETA, cart edits, preview/place, tracking and cancellation implemented. Simulator uses persisted timestamps; optional worker. |
| M3 | Exact /api/eval/token and /mcp with official MCP SDK Streamable HTTP. Eight typed tools, per-request bearer authentication and official SDK client tests; public deployment remains pending. |
| M4 | Genie chat calls real MCP tools; multi-turn cart edits, clarification, preview and explicit yes gate. Configurable LLM with labeled no-key demo; actual external model validation pending. |
| M5 | Diet, allergen, city, restaurant availability, persisted explicit caps and two-stage budget/high-value checkout enforced by services. Raw descriptions excluded. Host-side yes gate implemented; model never receives the placement capability or confirmation ID. |
| M6 | Reproducible HTTP/SSE sample-intent runner (40 official cases plus 3 supplemental). Local demo baseline measured; run actual LLM and commit generated report. |
| G1 | SSE chat and tool trace, text chunking after provider reply. |
| G2 | Conversation memory only; past-order preferences not implemented. |
| G3 | Live order progress via polling; SSE/WebSocket tracking not implemented. |
| Bonus | Not implemented. |

## Quality and production notes

- Never put tokens, passwords, database URLs or LLM keys in Git, browser logs, chat traces or public files.
- Public /api/eval/token is required; an optional single-worker rate limiter is implemented. Disposable-user retention/cleanup remains a production follow-up.
- The catalogue is synthetic, and allergen flags are not a guarantee of real-world safety or cross-contamination.
- Address coordinates come from caller-provided values, otherwise a deterministic city-center fallback flagged as approximate. Address geocoding/selection is pending.
- Dataset is_open is an authoritative snapshot. Decide whether/how to evaluate open_hours (including overnight ranges) separately without making automated tests time-dependent.
- Store exact rupee values internally in integer paise. Current Day 1 endpoint returns rupees.
- Never send the dataset's raw description field to a model; use typed, allow-listed fields.
- Deployment enables the local login/eval/chat throttle and uses public HTTPS with same-origin web requests. Test live PostgreSQL concurrency and verify end-to-end MCP/agent ownership enforcement before submission.

## Evaluation results

The Day 5 runner evaluates the production chat/MCP path and includes independent persisted cart/order verification. See the Day 5 verification below.

## AI usage log

| Date | AI assistance | User review |
|---|---|---|
| 21 Dec 2026 | ChatGPT inspected the supplied dataset, proposed the architecture, generated Day 1 Python scaffold, migration, importer and tests/documentation. | Review each file, reproduce the tests, write notes in your own words and record changes you make. |

| 22 Dec 2026 | ChatGPT implemented Day 2 typed commerce services, checkout confirmation, simulator, incremental migration and tests. | Review, reproduce tests and document your own changes. |

| 23 Dec 2026 | ChatGPT generated official MCP SDK adapter, shared token verifier, real TCP client tests and smoke client; diagnosed a local proxy configuration failure. | Run the smoke client/Inspector yourself and explain the adapter, authentication and settings. |

| 24 Dec 2026 | ChatGPT built the Genie MCP client, optional LLM adapter, confirmation orchestration, SSE endpoint, responsive web app and integration tests. | Review code, test with your own provider key and document any adjustments. |

| 24 Dec 2026 (Day 5) | ChatGPT implemented the reproducible evaluator, deployment bootstrap/Blueprint, throttles, order history checks and documentation; ran local demo evaluation and integration tests. | Run actual Gemini evaluation, deploy personally, verify live link, inspect failures and record your own changes. |

Keep the log up to date. Do not claim to have written or verified work you have not personally reviewed.

## Git

Create your own **new public** GitHub repository after the challenge unlock. Do not initialize it with a second README if pushing this existing project. From the extracted root:

```bash
git init
git branch -M main
git add .
git status --short
git commit -m "Day 1: inspect dataset and initialize commerce foundation"
git remote add origin https://github.com/YOUR_USERNAME/twiggy-genie.git
git push -u origin main
```

Review git status before committing. The .env, DB, dataset JSON and virtual environment are ignored. After the repo is created, check the repo's public visibility and make genuine commits as you develop.

## Read next

- ARCHITECTURE.md — target diagrams, data model, invariants and trade-offs.
- docs/DAY1_GUIDE.md — walkthrough of the code and practice tasks.
- docs/DAY2_GUIDE.md — commerce and confirmation flow.
- docs/DAY3_GUIDE.md — official MCP SDK and real-client walkthrough.
- docs/DAY4_GUIDE.md — agent, responsive web app and setup.
- docs/DAY5_GUIDE.md — evaluation, deployment, submission and walkthrough.
- docs/DATASET_AUDIT.md — measured dataset findings.

### Verification performed on 21 Dec 2026

- Actual v1 seed: 120 restaurants, 3,000 dishes.
- Alembic migration applied on SQLite; schema check found no new operations.
- PostgreSQL migration SQL generated offline (not applied to a live PostgreSQL server).
- Pytest: **14 passed, 2 third-party deprecation warnings**, 9.75 s in the development environment. This timing is test-suite runtime, not agent latency.
- Local Uvicorn HTTP smoke test: health, eval token, authenticated profile and R001 menu all returned HTTP 200.


## Day 2 API reference

| Method | Path | Purpose |
|---|---|---|
| POST | /api/catalog/search | Safe matched dishes, filters and ETA |
| GET | /api/cart | View user's cart |
| POST | /api/cart/items | Add, set, remove, swap or clear |
| POST | /api/orders/preview | Expiring confirmation for exact cart |
| POST | /api/orders/place | Confirm; may require second approval |
| GET | /api/orders/{order_id} | Persisted simulated status |
| POST | /api/orders/{order_id}/cancel | Cancel early stage order |
| PUT | /api/profile | Update preferences (invalidates confirmations) |
| POST | /api/auth/logout | Revoke current token |

Pricing: no invented delivery fees/taxes in the competition simulation, total is sum of dish prices times quantity. ETA is prep plus estimated travel. Explicit request caps stay in a cart until clear/checkout. Search defaults to profile budget unless an explicit request total is provided. Budget is a preference in the cart; exceeding the profile default or ₹2,000 requires a second approval. The server cannot independently ascertain consent from an external MCP client; Genie must gate placement on user consent. The simulator advances within 45 seconds for demos; optionally run `python -m scripts.simulate_orders`.

### Verification performed on 22 Dec 2026

- Existing SQLite Day 1 database migrated to revision f2386ab019cd. Alembic schema check: no new upgrade operations.
- Original and new backend pytest suite: **32 passed, 2 third-party deprecation warnings** in 23.22 seconds. Includes concurrent duplicate confirmation rejection on SQLite, hard budget persistence, allergen/diet/closed traps, profile edits, simulation and cross-user access.
- Local HTTP-style TestClient smoke test: filtered search produced real D2114 (₹272, 20 min estimated), cart add/preview/place returned successful responses.
- This is not M6: no LLM agent, no end-to-end sample-intent metrics, no live PostgreSQL or MCP client test yet.

### Verification performed on 23 Dec 2026

- Full backend suite: **36 passed, 3 dependency warnings** in 13.92 seconds.
- Official MCP SDK client: real TCP connection, negotiated protocol 2025-11-25, eight typed tools, safe search (Mysore Masala Dosa Regular, ₹272, 20 minutes estimated), simulated place/track/cancel, unsafe add rejection and replay rejection. Smoke passed.
- Official MCP Inspector CLI: tools/list returned exit 0; all eight tool names and input/output schemas verified.
- Confirmed absent/invalid/expired tokens and unexpected Host header rejected; cross-user tool calls rejected.
- Hosted URL, PostgreSQL, agent, end-to-end M6 intent metrics and browser/chat UI remain pending.

## Day 4: run Genie

Open http://127.0.0.1:8000/ after starting Uvicorn. Use the disposable demo login or sign up. No API key is needed for the labeled deterministic demo. To enable actual LLM tool calling, set GENIE_API_KEY, GENIE_BASE_URL and GENIE_MODEL in the private .env; restart the server. See [Day 4 guide](docs/DAY4_GUIDE.md) and [provider documentation](https://ai.google.dev/gemini-api/docs/openai).

Genie uses the same real Streamable HTTP MCP server as external clients, not duplicated commerce logic. Its SSE endpoint requires user authentication. Tool events stream as calls execute; reply text is chunked after the provider completes. The host—not the LLM—controls placement and stores the pending confirmation. Conversations are in-process (30-minute expiry, bounded capacity); run one worker for now. If hosting on a different port, set PORT or MCP_INTERNAL_URL appropriately and ensure the SDK Host allowlist covers the internal MCP origin.

### Verification performed on 24 Dec 2026

- Full backend suite: **41 passed, 3 dependency warnings** (20.12 seconds).
- Actual local browser: demo login, search/cart preview of ₹272, explicit yes, simulated order PLACED; 390px mobile viewport with no horizontal overflow; no browser JavaScript errors observed.
- Mock LLM tool-calling integration tested against real MCP. No external provider call made because no API key was supplied.
- M6 sample-intent evaluation metrics, deployment, real PostgreSQL validation, and live LLM validation remain pending. These test counts are not task success or provider latency/cost metrics.

## Day 5: repeatable evaluation and deployment

Read [Day 5 instructions](docs/DAY5_GUIDE.md). The deployment target is one Render Python web service with a persistent Neon PostgreSQL database. The Blueprint defaults to free compute for user choice; it sleeps on idle, so choose an always-on plan/host if required and verify it. The cloud build downloads the official archive, verifies checksum, applies migrations, fills an empty catalogue using bulk inserts and starts one worker. The actual public URL and PostgreSQL connection must be verified by the deployer.

```bash
# after starting the real LLM-enabled server:
PYTHONPATH=backend python -m scripts.evaluate --url http://127.0.0.1:8000 --mode llm --delay 6 --input-usd-per-million 0.30 --output-usd-per-million 2.50 --update-readme
```

These rates are published standard paid text rates for Gemini 3.5 Flash-Lite on 24 Dec 2026; check the model and actual tier. For a confirmed free-tier run pass 0 for both, or omit rates to report cost unavailable. The report shows actual usage and an estimated cost, not a bill. No external provider key is bundled.

<!-- LLM_EVAL_START -->
Latest actual LLM run (2026-12-25T13:42:05.775036+00:00, gemini-3.5-flash-lite): **20/25 (80.0%)**, 0 observed violations; mean 3.96 MCP tools, 38286 ms; estimated model cost unavailable. See [full report](evals/RESULTS.md).
<!-- LLM_EVAL_END -->

Day 5 local demo baseline (24 Dec 2026): **34/40 tasks (85%), 0 observed constraint violations, 3.42 average MCP tool calls, 502 ms mean end-to-end latency, $0 model cost** (no provider calls); 3/3 supplemental traps passed. See [DEMO_RESULTS.md](evals/DEMO_RESULTS.md) for every case and its result. Final local verification: 44 pytest tests passed (3 dependency warnings, 15.40 s); official MCP SDK smoke passed on a migrated, bulk-seeded local SQLite database. The baseline is not actual LLM task success. The new independent GET /api/orders endpoint is per-user and used to check persistence. Public onboarding and chat endpoints can be throttled by enabling PUBLIC_RATE_LIMITS=1, with single-worker in-memory buckets. Remaining limitations include provider quota, process-local conversation state, no distributed throttling and no verified production deployment.

Observed token usage cost estimate: $0.0757164 at the configured paid-tier rates. Complete cost unavailable due to missing provider usage records.

## Final Deployment Validation - 25 December 2026

- Automated tests: 57/57 passed.
- Completed live LLM benchmark: 20/25 (80%).
- Observed constraint violations: 0.
- Average MCP tool calls: 3.96.
- Average latency: 38.286 seconds.
- Observed token cost estimate: $0.0757164 at configured rates; complete cost unavailable due to missing usage records.
- Post-update targeted diagnostic: 2/6 official cases and 3/3 supplemental safety cases passed, with zero observed violations.
- Four official requests could not be fulfilled using the supplied catalogue.
- A subsequent full rerun was interrupted after connection errors; its incomplete results are not used as the published benchmark.

AI assistance: ChatGPT assisted with implementation, regression tests, evaluation analysis, and reliability improvements. The project owner ran the tests and deployed the application.


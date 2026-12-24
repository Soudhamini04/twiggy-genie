# Day 5: evaluation, deployment and final submission

## 1. Apply the ZIP to the original repo (Windows PowerShell)

Stop your own running Uvicorn terminal with Ctrl+C. Open a new terminal:
```powershell
cd "$HOME\Downloads\twiggy-genie-day1\twiggy-genie"
Expand-Archive -Path "$HOME\Downloads\twiggy-genie-day5-update.zip" -DestinationPath "." -Force
..\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "backend"
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q backend/tests
```

If already active, skip activation. No new schema migration is required. Keep your private .env and existing dataset. Start the service on port 8001:
```powershell
$env:PORT = "8001"
$env:MCP_INTERNAL_URL = "http://127.0.0.1:8001/mcp"
python -m uvicorn app.main:app --env-file .env --port 8001
```
Visit http://127.0.0.1:8001/ and verify an actual AI-mode reply, not demo. Use the working Gemini model in your .env. The current suggested model is gemini-3.5-flash-lite.

## 2. Run actual LLM evaluation

In a **second** terminal in the original repo, activate the same venv and set PYTHONPATH:
```powershell
cd "$HOME\Downloads\twiggy-genie-day1\twiggy-genie"
..\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "backend"
python -X utf8 -m scripts.evaluate --url http://127.0.0.1:8001 --mode llm --limit 3 --no-extras --report evals/SMOKE_RESULTS.md
```

If the smoke run succeeds (not provider 404/429), run the 40-case suite:
```powershell
python -X utf8 -m scripts.evaluate --url http://127.0.0.1:8001 --mode llm --delay 6 --input-usd-per-million 0.30 --output-usd-per-million 2.50 --update-readme
```

The 0.30 and 2.50 rates are the published Gemini 3.5 Flash-Lite standard paid text rates per million tokens as of 24 Dec 2026 (https://ai.google.dev/gemini-api/docs/pricing). Use rates for the actual model and tier you select; for a verified free-tier run use both 0 instead. The calculated model cost is an estimate, not a billing statement; cache discounts and infrastructure are excluded. If quota is limited, check Google AI Studio rate limits, increase --delay, or use --limit 25 (the competition minimum). Do not enable paid billing without deciding yourself. Every case is executed, including failures. Never manually edit successes or delete failed rows. If real provider usage is missing, the total cost estimate is reported unavailable. Delay is excluded from per-case latency.

The full report appears in evals/RESULTS.md and the README's marked latest-LLM block. Detailed JSON per-intent results appear under evals/runs/ (gitignored). Review failed rows before committing. The included evals/DEMO_RESULTS.md is a real local no-key baseline, not an LLM run. The three supplemental cases are separate from the official 40 and test real high-value and injected catalogue entries.

## 3. Review code, then push

```powershell
git status
git diff
git add .
git status
git diff --cached --stat
git commit -m "Day 5: reproducible evals and PostgreSQL cloud deployment"
git push origin main
```

Confirm .env, your Gemini key, PostgreSQL URL, DB files and venv are not staged. Review Git history for any secrets; rotate credentials if accidentally committed. The provided .env.example is safe to commit. Make sure the repository is public.

## 4. Provision PostgreSQL (Neon)

1. Open https://console.neon.tech/ and sign in. Create a project in a suitable region.
2. Open Connect. For this single-worker app, choose the **direct** connection string (connection pooling OFF) to allow startup migrations. Copy it privately. It normally begins postgresql:// and includes sslmode=require. The app maps this to the psycopg SQLAlchemy driver.
3. Keep the URL only in Render's private environment variable DATABASE_URL. Do not paste it into chat or source control.
4. Keep this database/project active through 31 Jan 2027, and review storage/compute limits.

## 5. Deploy the web/MCP service on Render

Open https://dashboard.render.com/. Sign in using GitHub. Choose New > Blueprint and select your public twiggy-genie repo, main branch. The provided root render.yaml sets up one Python web service. Set these **private** values when asked:

- DATABASE_URL: the direct Neon connection string
- GENIE_API_KEY: your working key
- GENIE_MODEL: gemini-3.5-flash-lite (or the model you actually tested)

GENIE_BASE_URL and PUBLIC_RATE_LIMITS are configured in the blueprint. Review instance plan and costs before applying anything. Free is the template default to avoid automatic paid selection; Render free sleeps after 15 minutes without traffic, then may take about a minute to cold-start. It is NOT guaranteed to satisfy the evaluator's always-available live-link requirement. An always-on paid instance or another host that guarantees uptime is preferable if you can afford it. Do not use ephemeral SQLite on the cloud. The same app can be hosted anywhere with Python/Linux, public HTTPS and persistent PostgreSQL.

If using New > Web Service instead of Blueprint, choose Python, branch main, repository root; enter:
- Build command: pip install -r backend/requirements.txt && PYTHONPATH=backend python -m scripts.download_dataset
- Start command: bash deploy/start.sh
- Health check: /api/health
- PYTHON_VERSION: 3.12.12
- DATABASE_URL, GENIE_API_KEY, GENIE_MODEL, GENIE_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai, PUBLIC_RATE_LIMITS=1

The startup script uses the provider PORT and RENDER_EXTERNAL_URL automatically. It runs Alembic migrations, seeds a fresh DB (skips existing complete catalogue), then starts a single Uvicorn worker. The build downloads the official dataset with checksum verification. Render logs should show "Seeded fresh catalogue" or "Catalogue already present; skipping seed".

Provider docs: https://render.com/docs/deploy-fastapi, https://render.com/docs/blueprint-spec, https://render.com/docs/free, https://neon.com/docs/connect/connection-pooling

## 6. Verify your real public URL

Copy the HTTPS origin from Render. Replace YOUR-SERVICE in the checks below. First open in an incognito/private window:
- https://YOUR-SERVICE.onrender.com/
- https://YOUR-SERVICE.onrender.com/api/health (expect 120 restaurants, 3000 dishes)
- https://YOUR-SERVICE.onrender.com/docs

Create a fresh disposable demo login, verify AI mode, order within a hard budget with a saved allergy, decline and confirm a preview, check order status. Test after browser close and after redeploy. In your local second PowerShell terminal:
```powershell
python -m scripts.mcp_smoke --url https://YOUR-SERVICE.onrender.com --demo-order
python -X utf8 -m scripts.evaluate --url https://YOUR-SERVICE.onrender.com --mode llm --limit 3 --no-extras --report evals/HOSTED_SMOKE.md
```
Verify 8 typed tools at https://YOUR-SERVICE.onrender.com/mcp with bearer authentication and actual streamed chat from the public origin. Public MCP clients on free Render may encounter cold-start errors: do not claim uptime until you verify after idle/restart. Don't submit localhost.

## 7. Explain the engineering

- The evaluation runner creates a fresh eval user for each sample via POST /api/eval/token, calls the production chat SSE endpoint, observes tool/cart/confirmation events, and independently reads cart and persisted order history. It validates order quantity, matching dishes, allergies, diet, price, ETA, restaurant and high-value confirmation. Clarifications and safe alternatives are scored differently from completed orders.
- GET /api/orders is authenticated and scoped to the requesting user's ID. Used for independent persistence checks, not model-generated claims.
- The official dataset contains contradictions: no Paneer Biryani at an open Pune restaurant, no restaurant called Spice House 7. The runner retains these failures in its denominator and adds actual catalogue-derived high-value and injection cases to test those mechanisms. Cases asking for chicken biryani in Delhi/Pune or nut-free vegetarian desserts within ₹150 in Mumbai/Hyderabad also cannot be fulfilled from the supplied open catalogue. Don't fabricate dishes.
- Day 5 improved no-match messaging with the named dish and city, adds deterministic initial ambiguity, rejects a yes received before a pending preview was ready, records model usage coverage, and adds throttling and repeatable DB bootstrap.
- A per-process request throttle reduces signup/login/eval/chat abuse, but is not a complete distributed production security layer. Single worker and process-local conversation memory remain required. Configure API quota/budget limits in the provider dashboard. Disposable accounts persist; add retention before real production use.
- No true provider-native token streaming or server-pushed order tracking; chat SSE streams tool activity and chunks completed text, order tracking polls. No real food delivery/payment. Deployment and actual LLM results must be verified by you.

## 8. Submit only when ready

Public GitHub repository URL (check incognito), public HTTPS live origin, and a three-line factual description. Suggested draft **only after verifying the LLM and deployment**:
"Twiggy Genie is a FastAPI food-ordering app and authenticated Streamable HTTP MCP server seeded with 120 restaurants and 3,000 dishes.
A Gemini tool-calling web agent uses the same eight MCP tools, with streaming chat, a live cart and code-enforced diet, allergen, budget and confirmation checks.
PostgreSQL persists user carts and simulated orders; reproducible intent evaluations and tests document behavior and limitations."

Be able to explain the confirmation flow, one failed intent and your fix, raw data injection handling, HTTP/SSE auth, database schema, and measured real eval results. Verify no credentials are in Git and review everything before locking links.

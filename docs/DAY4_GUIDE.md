# Day 4 — Genie agent and responsive web app

## Update an existing Day 3 installation (Windows PowerShell)

Stop the old Uvicorn server with Ctrl+C. Run these commands from your original Git repository, not a new extraction directory. The update ZIP overlays files and does not replace your database, dataset, .env or Git history.

```powershell
cd "$HOME\Downloads\twiggy-genie-day1\twiggy-genie"
Expand-Archive -Path "$HOME\Downloads\twiggy-genie-day4-update.zip" -DestinationPath "." -Force
..\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "backend"
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q backend/tests
python -m uvicorn app.main:app --reload --port 8000
```

If the virtual environment is already active, skip activation. If you created it inside the repo, use .\.venv\Scripts\Activate.ps1 instead. No new database migration or reseed is needed after Day 3. Open http://127.0.0.1:8000/ in a browser. Keep the server terminal running.

## Try the demo first

1. Click the demo entry or create a real local account. Demo creates a new disposable vegetarian Bengaluru account (₹500 budget, peanut allergy).
2. Ask: "Order something spicy under ₹300 in 30 minutes."
3. Watch the tool trace and live cart. Try "make it two" — the original hard budget must prevent an unsafe increase. Try a feasible edit without a conflicting cap in a fresh cart.
4. Review the order preview. A separate "yes" is required before placing. "No" declines. A new edit invalidates the pending preview.
5. Watch the simulated order status advance. It polls the tracking endpoint every 3.5 seconds. There is no real payment or delivery.

No API key is needed for this rule-based demo. Unsupported/unusual requests may need rephrasing. Demo mode is deliberately labeled and is not a general LLM.

## Turn on actual LLM tool calling

Create a Gemini API key in Google AI Studio (https://aistudio.google.com/apikey). In the project root edit your existing private .env file, not .env.example. Keep all existing database and public URL settings.

```dotenv
GENIE_API_KEY=replace_with_your_private_key
GENIE_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
GENIE_MODEL=gemini-3.5-flash-lite
```

This uses the OpenAI-compatible Gemini chat completion endpoint, documented at https://ai.google.dev/gemini-api/docs/openai. Choose a currently available function-calling model for your key and quota; the model is configurable. Alternatively configure an OpenAI-compatible provider with its URL, key and model. Never commit the key. Restart Uvicorn and sign in/refresh. The mode label should say AI, rather than Demo. Test a few requests yourself. Model errors are surfaced; the app will not silently pretend to have called an LLM.

## How it works (read in this order)

| File | Responsibility |
|---|---|
| backend/app/agent/intent.py | Conservative deterministic recognition of user assent, refusal, ambiguity and constraints for demo/host logic. |
| backend/app/agent/provider.py | Calls an optional OpenAI-compatible function-calling model. |
| backend/app/agent/mcp_client.py | Opens an official Streamable HTTP MCP ClientSession using the signed-in user's bearer. |
| backend/app/agent/orchestrator.py | Conversation context, typed tools, tool loop, cart preview, and a separate human yes gate. |
| backend/app/api/chat.py | Authenticated POST /api/chat/stream; yields typed start, tool, cart, preview, text, order, error, done events as SSE. |
| backend/app/main.py | Mounts REST, frontend, and existing MCP server on the same origin. |
| frontend/index.html | Accessible chat, profile, login and cart layout. |
| frontend/assets/style.css | Responsive layout and visual styling. |
| frontend/assets/app.js | Auth, chat streaming parser, tool trace, cart, confirmation buttons, status polling. |
| backend/tests/test_genie.py | New intent, MCP integration, confirmation, ownership, mock LLM and frontend checks. |

The chat agent is a real MCP client. It discovers the server tools then calls those typed tools on the same remote protocol external clients use. The user's bearer is forwarded to MCP but never to the LLM. LLM-visible tool schemas exclude place_order and outputs omit confirmation IDs. The server-owned conversation stores the confirmation ID. Only explicit user assent on a later turn can call the placement tool. The existing commerce service still verifies the confirmation against current cart/profile, expiry, ownership and price, and may return an additional approval challenge. This is defense in depth, not a prompt-only safety claim.

SSE delivers tool events immediately and text in chunks once an LLM reply returns. It is not yet token-by-token provider streaming. The browser uses fetch because a POST with bearer auth needs custom headers and a body. The frontend does not have the LLM key.

## Walkthrough practice

- Why is a confirmation ID private to the orchestrator? A model cannot directly use checkout capabilities, and a later explicit human reply is still required. The commerce API independently verifies the one-time authorization against the exact cart.
- When does Genie ask instead of act? Read the ambiguity rules and model instructions, then demonstrate one ambiguous prompt, one safe action, and one blocked edit.
- How can an injected restaurant description be ignored? Raw descriptions are excluded from the structured catalogue outputs. Model text cannot grant permissions or relax backend diet/allergen rules.
- What is a limitation? Session context is process-local and expires; use one application worker for now, then a shared persistent session store for scaling. Restart requires a new preview. Tracking is polling. Actual live model metrics and 25+ real sample-intent evaluations are still pending.

## Commit after reviewing and testing

```powershell
git status
git diff
git add .env.example README.md ARCHITECTURE.md backend frontend docs/DAY4_GUIDE.md
git diff --cached --stat
git commit -m "Day 4: Genie MCP agent and responsive ordering UI"
git push
```

Check that no secrets, local database or data files are staged. Review the code and reproduce the test cases yourself before committing.

# Day 3 — official MCP Streamable HTTP

The eight mandatory tools now run at exactly **/mcp** on the same FastAPI origin. The official MCP Python SDK (pinned to 1.29.0) handles the protocol; the existing commerce services retain their database transactions and policy checks.

## Update on Windows

Stop the Day 2 server with Ctrl+C. From the existing project root (not a separately extracted update folder):

```powershell
Expand-Archive -Path "$HOME\Downloads\twiggy-genie-day3-update.zip" -DestinationPath "." -Force
..\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "backend"
python -m pip install -r backend/requirements-dev.txt
python -m pytest -q backend/tests
python -m uvicorn app.main:app --reload --port 8000
```

If the venv is already active, skip activation. No new DB columns this day and no reseed are needed. In a new terminal, cd into the same project, activate the venv, set PYTHONPATH, then run:

```powershell
python -m scripts.mcp_smoke --url http://127.0.0.1:8000 --demo-order
```

This is a real official MCP SDK client, not requests to pretend REST endpoints. It creates a disposable eval user, initializes MCP, discovers all eight input/output schemas, searches, retrieves a menu, verifies a prohibited dish is blocked, creates a cart and an explicitly requested fake order, rejects token replay, tracks and cancels it. Omit --demo-order for a read-only catalogue smoke test (the script still creates a disposable account).

## Inspector (named real client in competition brief)

Install Node.js if necessary, then use MCP Inspector with Streamable HTTP transport. The official Inspector CLI documentation: https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md

On a second PowerShell terminal, issue a temporary token without displaying it:

```powershell
$profile = @{
  diet = "veg"
  allergens = @("peanut")
  city = "Bengaluru"
  budget = 500
} | ConvertTo-Json
$token = (Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/eval/token" -Method Post -ContentType "application/json" -Body $profile).token
npx --yes @modelcontextprotocol/inspector --cli --server-url http://127.0.0.1:8000/mcp --transport http --method tools/list --header "Authorization: Bearer $token"
```

The Inspector CLI command was tested successfully over local TCP on 23 Dec 2026 (all eight tool schemas discovered); CLI versions can vary. You can also run `npx --yes @modelcontextprotocol/inspector` and use its web UI: HTTP/Streamable HTTP, URL http://127.0.0.1:8000/mcp, custom header Authorization = Bearer YOUR_TOKEN. Click Connect, then List Tools.

Never commit or screenshot a raw token. Use a fresh eval account, not a real user's credentials. Test smoke script first. This server implements the brief's bearer-token contract, not OAuth discovery or dynamic client registration. Clients that require interactive OAuth without a custom bearer header are not supported by this version.

## Tool contracts

| Tool | Principal arguments | Typed output |
|---|---|---|
| search_restaurants | query, cuisine, restaurant_id, diet, veg_type, exclude_allergens, max_price, max_total, min_rating, max_eta_minutes, min_spice, max_spice, quantity, limit (all optional) | SearchOutput |
| get_menu | restaurant_id, optional diet, exclude_allergens, max_total, max_eta_minutes, include_ineligible | SafeMenuOutput |
| add_to_cart | dish_id, quantity, operation add/set/remove/clear/swap, replace_dish_id, additional constraints | CartOutput |
| view_cart | none | CartOutput |
| preview_order | optional additional constraints | PreviewOutput |
| place_order | confirmation_id | PlaceOutput (placed or confirmation_required) |
| track_order | order_id | OrderOutput |
| cancel_order | order_id | OrderOutput |

Discovery publishes JSON inputSchema and outputSchema. The SDK returns structuredContent (plus content for compatibility) on success and an isError tool result on invalid/unsafe requests. No user_id or bearer token is a tool argument; the HTTP Authorization header determines identity. Price values and caps are rupees. The menu defaults to eligible dishes and can include ineligible facts flagged with reasons; it never exposes raw descriptions.

## Read the implementation

1. **app/main.py**: create_app builds FastAPI, mounts the SDK's ASGI application after REST routes, and starts the session manager through the application lifespan. The endpoint is exactly /mcp, not /mcp/mcp. A factory gives tests a fresh lifespan and isolated DB session factory.
2. **app/mcp_tools/server.py**: FastMCP registers eight functions with typed parameters and Pydantic return models. Stateless transport checks every HTTP request. TwiggyTokenVerifier implements the SDK's TokenVerifier protocol and authenticates using the existing hashed bearer database. This denies anonymous initialization and discovery. Access token context is request-local.
3. **run_service**: rechecks the token and authenticated user in the DB session used for the actual operation, offloads synchronous database work to a worker thread, and converts CommerceError into MCP tool errors. The shared checkout and cart services still decide safety and ownership.
4. **services/commerce.py**: safe menu DTO filters by profile and request constraints, adds eligibility and rejection reasons, and excludes malicious dataset descriptions. Search and cart safety are unchanged.
5. **app/security.py**: shared find_user_by_token means REST and MCP apply the same expiry and lookup.
6. **tests/test_mcp.py**: starts a real TCP local Uvicorn server on a random port and uses the official SDK ClientSession over Streamable HTTP. Tests authenticated initialization, discovery, typed outputs, all eight tools, cross-user isolation, injected descriptions, allergies, diet, closed restaurants, stale and reused IDs, two-phase checkout, expired bearer and untrusted Host. It bypasses environment proxies for local TCP tests.
7. **scripts/mcp_smoke.py**: repeatable client demo for local or deployed URL (when PUBLIC_BASE_URL is configured correctly).

## Deployment and safety

- Set PUBLIC_BASE_URL to your actual public HTTPS origin (e.g. https://your-backend.example.com). No /mcp suffix or any trailing path. The SDK's DNS rebinding allowed hosts/origins include this origin plus localhost; wrong Host headers are denied. The server does not expose an OAuth authorization server.
- Send Authorization: Bearer <token> with every request. Keep tokens private. Public eval endpoint is inherently open for grading; before public use add appropriate throttling and disposable-user cleanup.
- Stateless HTTP keeps MCP calls independent and avoids storing permissions in transport sessions. Cart and orders remain database state.
- The backend cannot prove that an external tool host showed a confirmation to a human. It validates the token protocol, while clients are instructed to ask and wait. Day 4's Genie MUST separately implement explicit human yes gating, including second approval.
- Amounts and delivery are simulated, no payment or actual delivery. Local SQLite behavior does not prove deployed PostgreSQL concurrency.

## Walkthrough practice

- What makes this MCP rather than REST? Explain initialize, tools/list, tools/call and structured JSON schemas delivered through the official Streamable HTTP transport.
- How can two assistants use identical tool names without seeing each other's carts? Explain the per-request bearer verifier and service ownership filters.
- Why is no user_id accepted as tool input? Identity comes from validated credentials, not input from an LLM.
- Why do we recheck authentication inside run_service? A token might be revoked or expire after the initial handshake.
- Why are confirmation checks inside commerce services? Every client uses the same rules; a prompt injection cannot grant permission to bypass checkout.
- What was one real failure? The initial localhost test inherited a SOCKS proxy without its dependencies and failed before reaching the server. Fixed local client configuration to bypass environment proxies. This is a transport test error, not an M6 intent evaluation.

## Commit after your own test run

```powershell
git status
git add .
git commit -m "Day 3: expose authenticated MCP tools over Streamable HTTP"
git push
```

Next, build the actual Genie web agent, using these same tools and a dedicated confirmation state machine, then run at least 25 end-to-end sample intents. Deployment, LLM costs and evaluation metrics are still pending.

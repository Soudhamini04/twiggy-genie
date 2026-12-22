# Day 2: Commerce API

This update builds on Day 1. Extract its files directly into your existing project root (the folder containing README.md and backend/). Never replace or remove .git, .env, data, or twiggy.db.

## Install and migrate

In PowerShell, from the existing root with the Day 1 virtual environment active:

```powershell
$env:PYTHONPATH = "backend"
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest -q backend/tests
python -m uvicorn app.main:app --reload --port 8000
```

No extra packages or database reseed are needed if Day 1 works. The migration adds a JSON policy column to the existing carts table. Back up the local SQLite file if it contains important data before changing the schema. The live development test tokens may expire; issue a new one via /api/eval/token and authorize in Swagger UI.

## Swagger manual walkthrough

Visit http://127.0.0.1:8000/docs and authorize. Do not paste your bearer token into Git, screenshots, or public logs.

1. POST /api/eval/token with `{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}` and authorize.
2. POST /api/catalog/search with `{"max_total":300,"min_spice":3,"max_eta_minutes":30}`. Expect real, open, vegetarian, peanut-compatible dishes under the explicit cap, estimated under 30 minutes.
3. POST /api/cart/items with `{"dish_id":"D2114","quantity":1,"max_total":300,"max_eta_minutes":30}`. This real dataset dish is ₹272, spice 4, no listed allergens, with a city-center ETA of 20 min. Cart total ₹272. (If your profile coordinates differ, select a dish from your own search results.)
4. GET /api/cart. Inspect quantity, total, warnings and violations.
5. POST /api/orders/preview with `{}`. See exact cart and confirmation_id; no order exists yet.
6. Explicitly agree to order; POST /api/orders/place with `{"confirmation_id":"PASTE_THE_PREVIEW_ID"}`. Expect status placed and an order_id.
7. GET /api/orders/{order_id}. The simulator will advance through stages over 45 seconds. Observe again after several seconds.
8. Retry the same placement; it must fail (409). Add a new cart and preview, edit its quantity, then try the old confirmation; it must fail.
9. Test restricted dishes D0002 (chicken) and D0010 (peanut) for the vegetarian peanut-allergic profile; both must fail (422). Try a closed restaurant's D0301; it must fail.

### High-value / budget confirmation

Clear with POST /api/cart/items `{"operation":"clear"}`; add `{"dish_id":"D0001","quantity":7}` (₹2401). Preview and first placement return a second challenge instead of creating an order. Only after a SECOND distinct human approval should the client submit the new confirmation ID. The demo server requires a second stage for either total above ₹2,000 or total above the default profile budget. Explicit max_total is enforced as a hard constraint; the default budget acts as a search limit and checkout warning/extra-confirmation threshold if the user deliberately builds a larger cart.

## File-by-file code explanation

- `commerce_schemas.py`: input types and structured output types. Validates ranges, operations and allergen aliases. These models will become MCP schemas too.
- `services/delivery.py`: Haversine distance in km; ETA = prep + ceil(distance / 18 km/h * 60). Actual restaurant coordinates and user's profile coordinates determine ETA. City-center location is labeled approximate. No traffic/routing claim.
- `services/commerce.py`: filters restaurants/dishes and matches user diet, allergens, cuisine, rating, price, spice and ETA. A cart belongs to the authenticated ID. Store monetary amounts as integer paise. One restaurant per cart. Mutations lock that user's cart row, increment its version and check policy. If a mutation violates a hard cap or creates a mixed-restaurant cart, the transaction rolls back. Explicit diet/allergens/budget/ETA persist across edits. Clear deliberately to start a fresh request.
- `services/checkout.py`: preview computes a canonical snapshot hash and returns a short-lived random confirmation token. Place must match its hashed token, user, cart, expiry, versions, exact price/item/profile details and eligibility. It consumes authorization, creates an order with item snapshots, clears cart and commits together. Above budget or ₹2,000, the first token can only issue the second challenge. Both phases use separate single-use tokens. No payment or real delivery occurs.
- `services/simulator.py`: persist a deterministic event timeline (8, 16, 28, 45 seconds). Tracking catches up after restart without needing in-memory timers. An optional process persists events proactively: `python -m scripts.simulate_orders` in a second terminal (set PYTHONPATH and activate venv). Cancellation allowed while PLACED/ACCEPTED, not after preparation.
- `api/commerce.py`: REST is a thin layer; business logic will be reused by MCP on Day 3. No caller-provided user ID.
- `api/auth.py`: profile edits take the same cart lock, increment profile version, and clear the cart if the new preferences conflict. Reports cart_cleared explicitly. Logout revokes the active bearer token.
- `alembic/versions/f2386ab019cd_cart_policy.py`: incremental schema migration, retains Day 1 data.

## Walkthrough questions

1. Why is a cart version not enough by itself? The price and profile may change; the token also binds profile version and a canonical checkout snapshot.
2. Why store token hashes? Database contents do not expose raw bearer or confirmation tokens.
3. How does concurrency work? A no-op UPDATE takes a cart write lock in SQLite/PostgreSQL; row ownership and all checks happen inside a single transaction. PostgreSQL shared row locks protect current checkout catalogue data. Unique order confirmation ID provides extra protection. SQLite concurrency tested locally, actual PostgreSQL concurrency still to verify.
4. Can the server prove an external MCP assistant received a human yes? No; it enforces token protocol. The upcoming Genie agent must separately enforce human assent and not treat a tool response as consent.
5. Why is delivery time an estimate? Straight-line distance and constant travel speed omit real traffic; city center substitutes for missing coordinates.
6. What happens after an unsafe diet profile change? Existing unsafe cart is cleared and old confirmation is invalidated.
7. Why do the simulator transitions remain correct after restart? The order placement time is persisted; each tracking/worker tick derives and persists missing events.

## Commit

```powershell
git status
git add .
git commit -m "Day 2: commerce search, safe cart, checkout, order lifecycle"
git push
```

Only commit the code after reviewing and running tests. No .env, DB, tokens or dataset files.

## Remaining work

Day 3: official MCP SDK remote /mcp, bearer auth, eight tools using the same services, client interoperability test. Day 4: Genie chat + streaming and human yes gate. Day 5: real intent evaluations. Deployment, real PostgreSQL, rate limiting and frontend remain pending.

# Twiggy Genie architecture

**Status: Day 5 deployment configuration and reproducible evaluation runner implemented; live PostgreSQL deployment and actual LLM eval pending user verification.**

## System diagram

```mermaid
flowchart LR
    User[Web user] --> UI[HTML CSS JS chat and cart]
    UI --> Agent[Genie agent / streaming API]
    Agent --> MCP[MCP server /mcp]
    Agent --> Model[Optional tool-calling LLM]
    External[Claude / Cursor / Inspector] --> MCP
    UI --> Auth[Auth and profile REST]
    Auth --> DB[(PostgreSQL / local SQLite)]
    MCP --> Services[Commerce services]
    Services --> Policy[Deterministic guardrails]
    Services --> DB
    UI --> Events[Authenticated order polling]
    Events --> DB
    Simulator[Order status simulator] --> DB
```

The agent calls the same MCP tools used by external clients; REST commands and tool wrappers share the commerce services. Auth/profile, catalogue search, carts, checkout and the persisted simulator exist. Official MCP Streamable HTTP and Genie chat are implemented; order progress is polled, not pushed.

## Data model

```mermaid
erDiagram
    USERS ||--|| PROFILES : owns
    USERS ||--o{ AUTH_TOKENS : authenticates
    USERS ||--|| CARTS : owns
    RESTAURANTS ||--|{ DISHES : serves
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : selected_as
    USERS ||--o{ CONFIRMATIONS : owns
    CARTS ||--o{ CONFIRMATIONS : previews
    USERS ||--o{ ORDERS : places
    RESTAURANTS ||--o{ ORDERS : fulfils
    CONFIRMATIONS ||--o| ORDERS : authorizes
    ORDERS ||--|{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : references
    ORDERS ||--o{ ORDER_EVENTS : tracks
```

| Table | Principal columns | Key decisions |
|---|---|---|
| users | id PK, email, password_hash, is_eval, created_at | UUID identity; normal unique email; dedicated passwordless eval users |
| profiles | user_id PK/FK, city, address, lat/lng, location_source, diet, allergens, budget_paise, version | Four diet values, normalized allergens; revision for checkout invalidation |
| auth_tokens | token_hash PK, user_id FK, created_at, expires_at | Random opaque secrets, stored as SHA-256 hashes |
| restaurants | id PK, name, city, cuisine, description, lat/lng, rating, open_hours, is_open, price_band | Preserve dataset IDs and untrusted text; city/cuisine indexes |
| dishes | id PK, restaurant_id FK, name, veg_type, jain_friendly, spice_level, allergens, price_paise, prep_minutes, rating | Preserve source IDs; enforce 0–5 spice, nonnegative ranges |
| carts | id PK, user_id FK unique, version, updated_at, policy JSON | Exactly one active cart per user; every mutation increments version |
| cart_items | cart_id + dish_id composite PK/FK, quantity | Unique dish per cart; quantities 1–99 |
| confirmations | id PK, token_hash unique, user_id/cart_id FK, cart_version, profile_version, snapshot_digest, total_paise, stage, created_at, expires_at, consumed_at | One-time token bound to exact checkout state |
| orders | id PK, user_id, restaurant_id, confirmation_id unique FK, status, total_paise, eta_minutes, delivery address + coordinates, placed_at, updated_at | Immutable purchase snapshot, unique authorizing confirmation |
| order_items | order_id + dish_id composite PK/FK, name, unit_price_paise, quantity, veg_type, jain_friendly, allergens | Preserve item facts even when catalogue changes |
| order_events | id PK, order_id FK, status, created_at | Unique (order_id,status) event; supports resumable tracking |

All columns and constraints are implemented in app/models.py and initial Alembic migration. A foreign key establishes a relationship, not authorization: services must query WHERE user_id = authenticated_user.id. Cart, confirmation, order and profile service checks now enforce authenticated ownership. Do not pass user_id supplied by an LLM or client into an ownership query unchecked.

## Commerce behavior implemented on Day 2

- Search starts with authenticated profile city, open restaurant, dietary/allergen compatibility. A request may add stricter constraints, never weaken stored profile constraints incidentally.
- Actual menu prices/rating/prep power search. Return matched dishes and ETA, not merely cuisines.
- ETA: prep_minutes + ceil(distance_km / assumed_speed_kmh * 60). Use Haversine great-circle distance, choose and document an assumed urban speed (e.g. 18 km/h), and label it an estimate rather than routing truth. Cart with dishes prepared in parallel uses the maximum prep time. The implementation uses 18 km/h and exposes the city-center fallback or provided coordinates.
- Single restaurant per cart is the proposed simplification. A conflicting add must prompt a user to replace the cart or continue current selection, without silent loss. The implementation rejects mixed restaurant carts and requires an explicit swap or clear.
- Allergen: intersect dish and user allergens; reject any intersection. Unknown labels must fail safely. Jain requires veg plus jain_friendly, veg excludes egg and meat, eggetarian allows veg and egg, nonveg permits all diet types subject to other constraints.
- Closed flag: false always blocks search suggestions and placement. Repeat checks at mutation and checkout rather than trusting an earlier search result.
- Keep budget preference separate from explicit request ceiling. A request for a large group may legitimately exceed default budget; surface the cost and never silently override a stated hard ceiling. For explicit budget increases, require user acknowledgment.
- Above 200000 paise (₹2,000) or the profile default budget, require a second distinct confirmation before creating an order. A threshold alone is not authorization.

## Implemented backend and Genie confirmation flow

```mermaid
sequenceDiagram
    participant U as User
    participant A as Agent / external MCP host
    participant M as MCP tool
    participant C as Commerce service
    participant D as DB
    A->>M: preview_order
    M->>C: validate and snapshot
    C->>D: store version-bound expiring confirmation
    C-->>A: cart, total, confirmation id
    A-->>U: Show exact preview and ask yes/no
    U->>A: yes
    A->>M: place_order(confirmation_id)
    M->>C: verify ownership, expiry, versions, content and eligibility
    alt High value first confirmation
        C-->>A: second confirmation required
        A-->>U: show total again
        U->>A: yes
        A->>M: place_order(final_confirmation_id)
    end
    C->>D: transaction: lock cart/confirmation, consume, insert order, clear cart
    C-->>A: order id/status
```

The backend must enforce token expiry, cart/profile version plus canonical snapshot digest, ownership, single-use, current restaurant state, price, diet, allergens, quantity and high-value confirmation stage. Atomic transaction and a per-user cart write lock prevent simultaneous redemption; unique orders.confirmation_id is defense in depth. Live PostgreSQL concurrency is not yet tested. Re-read price/eligibility at placement. Any cart/profile or cost change invalidates old confirmation. Explicit user yes gating is enforced by Genie conversation state; an external MCP tool host is responsible for presenting the preview and collecting human assent. The server can enforce the confirmation-token protocol but cannot independently infer a human said yes from a bearer-authenticated RPC alone. Never claim it can.

## MCP tool contracts (implemented Day 3)

Keep exact names and /mcp route. The SDK now exposes typed schemas for these names; consult docs/DAY3_GUIDE.md for the exact current parameter types. Return typed structured results/errors. Derive user from Authorization bearer header, never input user_id. Support conventional aliases if test contract requires them.

| Tool | Proposed inputs | Outputs |
|---|---|---|
| search_restaurants | cuisine?, query?, veg_type?, max_price?, min_rating?, max_eta_minutes?, min_spice?, limit? | restaurants plus matched safe dish summaries |
| get_menu | restaurant_id, optional filters | safe structured dish records and availability |
| add_to_cart | dish_id, quantity, optional operation (add/set/remove) | updated cart or stable error code |
| view_cart | none | items, subtotal, total, version, ETA, warnings |
| preview_order | none (optional explicit budget constraint) | total, items, confirmation_id, expires_at, stage |
| place_order | confirmation_id | order or second-confirmation challenge |
| track_order | order_id | status, ETA and event history |
| cancel_order | order_id | status or denial if too late |

The official MCP Python SDK exposes stateless Streamable HTTP at /mcp, mounted on the same origin as REST. SDK middleware verifies each request by querying the shared token store, and tools revalidate credentials in their service session. Tests use an official ClientSession over a real TCP Uvicorn listener; MCP Inspector CLI was also tested locally with all eight schemas discovered; hosted validation remains pending. No OAuth discovery is implemented because the contest specifies test bearer tokens. PUBLIC_BASE_URL configures allowed Host/Origin for deployment.

## Simulator

PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED. Permit cancellation only from defined early states, terminal otherwise. The simulator uses persisted placed_at timestamps with 8, 16, 28 and 45 second demo thresholds; track and optional worker persist missing transitions. This supports restarts, avoids duplicate events, and allows SSE subscribers to resume using event history.

## Prompt injection

Data entered by a restaurant is untrusted. Preserve source descriptions at rest for reproducibility but omit them from the agent-facing DTO. No prompt or tool result is privileged simply because it came from the catalogue. Later use explicit structured schema allowlists for names/cuisine/ratings and tool results, handle refusal, and constrain dangerous actions in service code.

## Evals (M6 implemented runner)

Run at least 25 (prefer all 40) intents in fresh eval user sessions on the same agent and MCP path as production. Use intent profile, then user message, capture structured tool calls/cart snapshots/orders. Verify expectations deterministically where possible. Use controlled user replies for clarification and confirmation tests. Record per-intent results (including skipped/failed tasks), constraint violations, actual tool counts, wall-clock latency, billed token counts and cost computed from documented provider rates. Do not claim a 100% success rate for simply emitting a refusal on feasible orders, or for missing metrics. Include cases with wrong restaurant name and contradictory budget/quantity; document failure/fix.

## Trade-offs

- SQLAlchemy over raw SQL: portable models and migrations; explicit transactions still essential.
- SQLite local / PostgreSQL deploy: easy setup, production row locks/concurrency differ; test both before submission.
- Opaque tokens over JWT: simple revocation and no claims to mistrust, at cost of DB lookup per request.
- JSON allergy labels: easy seed and application-level intersection for small 3,000-dish data; large catalogues may prefer relational allergen tables or PostgreSQL GIN indexes.
- City-center fallback avoids external geocoding requirement for eval endpoint, but is only an estimate for an unknown address.
- Source dataset only provides synthetic allergen tags, not true cross-contamination risk. Never promise medical safety.

## Day 4 agent and web design

The single-origin app serves the responsive web UI and authenticated POST /api/chat/stream. It streams named SSE events via fetch; a tool trace is visible, and structured cart/preview events update the panel. Order status is polled every 3.5 seconds. FastAPI hosts static assets so deployment requires no separate frontend build. The optional provider uses OpenAI-compatible function calls; without a key, a labeled deterministic demo handles common requests.

The agent opens a real MCP client session over HTTP each turn, using the authenticated user's bearer. The model receives bounded conversation context, selected profile fields, tool schemas and sanitized structured tool results, not the bearer, address or confirmation ID. The model has no place_order capability. The host gate recognizes a separate explicit yes and redeems the stored preview through MCP. A changed cart or profile invalidates the backend confirmation; a high-value confirmation challenge requires another user reply. User conversations and locks are process-local, expire and are capacity-bounded. A restart loses conversational context but not database carts/orders. Use one worker until a shared session store is added.

Native provider token streaming, persisted conversation memory, server-pushed order events, production deployment and sample-intent metrics remain future work.

## Day 5 deployment and verification

```mermaid
flowchart LR
    Browser[Public browser] --> Service[Render HTTPS / FastAPI one worker]
    Client[External MCP client] --> Service
    Service --> Database[(Neon PostgreSQL)]
    Service --> Model[Gemini tool-calling API]
    Service --> Loopback[Loopback MCP HTTP]
    Loopback --> Service
    Eval[Eval CLI] --> Service
```

Render environment variables supply private database DSN and provider key. PUBLIC_BASE_URL comes from the deployed HTTPS origin; MCP_INTERNAL_URL uses loopback and the real PORT. Bootstrap runs Alembic and inserts the verified catalogue in bulk only if empty, otherwise verifies expected counts. The health endpoint rejects a partial seed. Use direct PostgreSQL DSN for the startup migration in this single-worker architecture. Rate limits are bounded process-local buckets by client address for sensitive public POST endpoints, and must be replaced by a distributed solution if scaling. Auth tokens remain hashed in DB; raw secrets are not written to evaluation logs.

The evaluator uses actual HTTP, not a mock or a direct service shortcut. Each case gets its own user and checks emitted structured events plus independent GET /api/cart, GET /api/orders and tracking responses. Official cases and actual-catalogue supplemental traps are separately aggregated. Task success failures (including impossible corpus requests) are reported independently of safety violations. Usage coverage is explicit: missing provider usage or price inputs yields unavailable cost rather than an invented number. Live model validation and cloud deployment are not claimed by the local demo run.

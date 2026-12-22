# Day 1 guided implementation

Work in the order below. Do not just copy the project into GitHub: run it, understand it and make at least one small change yourself.

## 1. Read the data

Open data/restaurants.json, dishes.json and intents.json after running the downloader.
- DATA path uses pathlib and is relative to the script, not your shell's current folder.
- read_catalogue validates exact IDs, unique counts and references.
- seed merges rows by primary key, imports parent restaurants first, then commits all rows in one transaction.
- price is multiplied by 100 so money uses integer paise internally.
- Run the seed twice and inspect the unchanged counts; this is idempotence.

## 2. Read db.py and models.py

DeclarativeBase lets SQLAlchemy describe each Python model as a database table. mapped_column defines types, foreign keys, uniqueness and constraints. A session is a transaction-scoped unit of work. get_db yields one session per request and closes it afterwards. SQLite needs PRAGMA foreign_keys=ON explicitly.

Alembic upgrade head applies the versioned migration. After you change models later, inspect the generated revision before running it. Do not use automatic create_all at production startup to replace migrations.

Exercise: Draw arrows from CartItem to Cart and Dish. Explain which two columns prevent duplicates.

## 3. Read schemas.py

Pydantic schemas validate client input before handlers run. ProfileInput accepts exactly the four diet labels from the evaluation contract, validates city and budget, normalizes known allergen aliases, and requires either both coordinates or neither. It rejects unexpected fields like client-supplied user_id.

The schema recognizes the seven available allergen categories; unsupported labels are rejected because this catalogue does not substantiate their safety. ProfileOutput exposes selected safe fields, not a raw User database record.

Exercise: in Swagger, send an invalid diet and an unknown city. Inspect the 422 error.

## 4. Read security.py and api/auth.py

- A password is hashed with Argon2, not encrypted or stored in plaintext.
- A raw token is created with secrets.token_urlsafe(32); only SHA-256 digest and expiry are retained.
- A token comes from the Authorization header via HTTPBearer. The service hashes it, queries for an unexpired digest, and returns the database User.
- signup makes real accounts; eval_token makes new synthetic passwordless accounts. add_account creates the user, profile, cart and token in a single DB transaction.
- A flush sends pending rows to DB without committing; a commit finalizes the transaction.
- Signup requires a delivery address; eval endpoint uses city center if no coordinates were supplied.

Exercise: get two eval tokens and call /api/profile using each. Verify different user IDs. Try using a random token.

## 5. Read api/catalog.py and services/guardrails.py

Menu retrieval uses the dataset restaurant ID, typed DTOs, and ordered dishes. It does not return restaurant descriptions to reduce injection exposure. This is a catalogue read, not a safety-filtered recommendation; do not confuse raw availability with eligibility.

The guardrail helper checks a profile, restaurant and dish. It reports every rejection reason; no LLM is trusted to decide whether a dish conflicts with known allergies or diet. Day 2 must call the helper in the actual cart and checkout mutation services. It is not enough to have a tested helper that is never used.

Exercise: test veg and Jain against D0001. It is vegetarian but not Jain-friendly. Explain the difference.

## 6. Run tests and understand results

Run the pytest command in README. Tests cover imports/idempotence, zero spice, fresh account/cart isolation, invalid/expired token, signup/login, malformed profiles, known allergen normalization, real menu IDs and description omission, and diet/allergen policy. These are *not* end-to-end LLM intent evaluations.

## 7. Review and commit

Check git status; confirm .env, DB file, private keys and downloaded data do not appear. Create the actual GitHub repo yourself and push only reviewed work. Keep commits meaningful; add actual changes on later days. Record AI assistance in README. Don't claim production deployment yet.

## Walkthrough self-check

1. Why use a bearer token rather than allowing a user_id argument?
2. How is an eval user isolated from another eval user?
3. Why store paise?
4. What is the difference between a foreign key and an ownership check?
5. Why did the spice schema allow 0?
6. Why omit restaurant descriptions from the LLM tool result?
7. Why is profile version as important as cart version when validating confirmation?
8. Does a confirmation token prove human assent in a third-party client? No; the host must collect assent, while the server enforces authorization protocol.
9. What is implemented today and what remains?

Day 2: search and Haversine ETA, cart mutations, strict eligibility, preview/place confirmation flow, order tracking and cancellation, transactional tests.

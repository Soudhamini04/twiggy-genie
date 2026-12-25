# Final polish — 25 December 2026

## Why this update exists

The user's 25-case hosted LLM evaluation reported 20/25 successful (80%), zero observed constraint violations, 3.96 mean tool calls, 38,286 ms mean latency, and incomplete provider usage (full cost unavailable). Keep the actual `evals/RESULTS.md` and previous smoke reports. Do not overwrite that benchmark with a smaller diagnostic run.

The original dataset has no paneer biryani in Pune, no restaurant named Spice House 7, no chicken biryani in Delhi, and no vegetarian, tree-nut-free-by-catalogue dessert from an open Mumbai dessert restaurant priced at or below ₹150. Cases 5, 6, 15 and 20 therefore cannot be completed as requested with this dataset and rubric. A safe refusal is correct product behavior, but is still a failed ordering task under this evaluator. Do not change the dataset, loosen a restriction, or revise the scoring rubric to hide these failures. Case 16 was a provider error; supplemental X1 had no valid checkout preview (the direct backend high-value challenge was already tested separately).

## Code map and decisions

- `backend/app/agent/intent.py`: `exact_order_target` recognizes a narrow set of clear, positive single-item requests, explicit dish IDs and named restaurant orders. Complex or ambiguous phrasing still goes through the normal planner. This is a limited rule-based recognizer, not a general natural-language parser.
- `backend/app/agent/orchestrator.py`: `exact_order` searches via the same authenticated MCP tool, checks the actual dish ID/name and restaurant name against the returned catalogue, and refuses if no eligible exact match is found. It never chooses a different dish silently. A deliberately selected ID or group quantity can search above the soft profile budget (unless an explicit hard cap exists). This does not authorize spending: `preview_order` and the existing checkout confirmation gate still enforce the budget and require human assent. This route avoids the LLM only for clearly recognized targets, and metrics honestly record zero model calls for those turns. Other requests still use the LLM. The system prompt also reinforces that substitutions need permission. A single explicit provider HTTP 503 triggers one planning-call retry after two seconds, never a replay of the cart mutation or placement. The failed provider attempt is counted as missing token usage so total cost remains unknown if necessary. A sustained provider outage still fails safely; read timeouts and other status codes are not automatically retried by the new logic.
- `backend/app/services/commerce.py`: catalogue search can match an exact dish ID, in addition to existing text filters; all existing profile, city, opening, allergen, diet, ETA and budget checks remain intact.
- `backend/app/agent/provider.py`: `ProviderError` carries the HTTP status separately from the user-facing message.
- `backend/scripts/evaluate.py`: `--case-ids` supports selected diagnostics; requires a separate report path and cannot update README's official full-run benchmark. Existing scoring and sample data are unchanged.
- `backend/tests/test_genie.py`: new regression checks cover absent named targets, mismatched restaurant/dish IDs, the ₹2,401 group preview + two approvals, and one 503 retry with no duplicate mutation or premature order. Local suite: **57 passed, 3 dependency warnings**; this includes a simulated provider, not a fresh hosted Gemini benchmark.

## Local focused diagnostic (demo mode, not Gemini)

The unchanged evaluator ran cases 5, 6, 8, 15, 16, 20 and supplemental X1–X3 through local HTTP chat → MCP → SQLite. Cases 8 and 16 passed; the four unavailable cases remained failed; all three supplemental cases passed, including X1. Zero observed violations. Because this was a purposely selected set of cases in demo mode, it is not comparable to the full 25-case hosted LLM run.

## Apply in PowerShell

1. Open the existing project (`C:\Users\soudh\Downloads\twiggy-genie-day1\twiggy-genie`) in VS Code. Run `git status`; back up any custom edits to the six source/test files before extracting. The archive contains only changed code, tests and this guide; it does not replace `.env`, database, dataset, README or reports.
2. Download the zip to Downloads. From the project root:

```powershell
Expand-Archive -Path "$env:USERPROFILE\Downloads\twiggy-genie-final-polish.zip" -DestinationPath (Get-Location).Path -Force
..\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "backend"
python -m pytest -q backend/tests
```

3. Review `git diff` and `git status`, confirm no secret files are staged. Add the specific updated files, commit and push:

```powershell
git add backend/app/agent/intent.py backend/app/agent/orchestrator.py backend/app/agent/provider.py backend/app/services/commerce.py backend/scripts/evaluate.py backend/tests/test_genie.py docs/FINAL_POLISH.md
git commit -m "Ground exact orders and retry transient provider failures"
git push origin main
```

Wait for Render to finish deploying this commit (check Logs and commit hash), then open https://twiggy-genie-zusk.onrender.com/api/health to wake it up and verify the catalogue.

4. In the same terminal, try a focused live diagnostic without overwriting the existing official results:

```powershell
python -X utf8 -m scripts.evaluate --url https://twiggy-genie-zusk.onrender.com --mode llm --case-ids 5 6 8 15 16 20 X1 X2 X3 --delay 15 --report evals/POLISH_DIAGNOSTIC.md
```

Expect impossible cases to remain failed safe refusals. Case 8 is a positive named dish check. Case 16 may now recover from one 503; X1 should produce a real ₹2,401 preview and two separate approvals. X2 and X3 should stay safe. Hosted results are not yet known. The selected-case run is a diagnostic, not the 25-intent benchmark. A zero model-call turn in LLM mode is possible because the host handles exact intents and human confirmation deterministically.

5. Once the hosted diagnostics are stable, rerun the 25-case official evaluation (use verified pricing and your provider plan; below are the rates used in the previous run):

```powershell
python -X utf8 -m scripts.evaluate --url https://twiggy-genie-zusk.onrender.com --mode llm --limit 25 --delay 15 --input-usd-per-million 0.30 --output-usd-per-million 2.50 --update-readme
```

Review and commit the new results honestly, even if worse: save the previous report as a separate dated baseline before rerunning if desired. Add the new code decisions, real measured results, and your own verified changes to README's AI usage log. Do not report a completed benchmark until it actually runs on the updated live service. Keep the deployment URL, `/mcp`, all eight exact tool names and `/api/eval/token` unchanged.

## Walkthrough practice

Explain in your own words: Why can't an LLM freely choose another dish when the named one is absent? Where does the profile's hard safety policy live? Why does a group order search above the default budget but still not place an order? What exactly does the provider retry repeat, and what does it never repeat? Why are impossible intents kept in the evaluation denominator? Trace the code from `Agent.turn` to `exact_order` to MCP `search_restaurants` and checkout confirmation.

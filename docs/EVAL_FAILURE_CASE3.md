# Iteration after real hosted LLM smoke run — 25 Dec 2026

User-provided actual hosted smoke results before the change: 2/3 passed (66.67%), no observed constraint violations, 5.67 mean MCP tools, 38,971 ms mean elapsed time, 33,278 prompt and 329 completion tokens (11 provider calls; no missing usage records; cost unavailable because no rates supplied).

Case 3 (nonveg, shellfish allergy, Chennai: "I want prawn curry") failed the task-level refusal/alternative rubric despite no observed safety violation. The output did not provide a meaningful specific refusal or alternative. The original code included direct ingredient conflict explanations in the demo planner only; actual LLM mode depended on model wording. Backend catalogue validation remained the authoritative safety mechanism.

Change: shared direct_food_conflict() in agent/intent.py identifies plainly requested named ingredients/dishes that clearly conflict with saved or stricter request-specific restrictions. The orchestrator checks this in both modes before a model planning call, clears stale suggestions, explains the conflict and asks whether the user wants a compatible alternative. Negated ingredient mentions are ignored by the conservative shortcut; it cannot infer all forms of natural language. The backend still checks every actual dish and checkout. New tests exercise mock LLM mode and ensure that no tool mutation or provider call occurs on direct conflicts; a separate test covers exclusions and diet. This is an assistant UX improvement, not a relaxation or rewrite of eval scoring.

Retest the hosted smoke and run at least 25 official intents. Record the measured post-change results, including any failures, in README/RESULTS. Do not claim a successful retest until it has run.

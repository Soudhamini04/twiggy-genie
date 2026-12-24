# Genie web frontend

Responsive HTML, CSS and vanilla JavaScript, served by FastAPI at /. No Node build or additional frontend service. Same-origin REST and SSE simplify the setup. Start the backend as described in ../docs/DAY4_GUIDE.md.

Includes authentication, disposable demo, preferences, chat, readable MCP activity, cart and secure preview, order progress through polling. The backend determines whether the available mode is Demo or LLM. All orders are simulated.

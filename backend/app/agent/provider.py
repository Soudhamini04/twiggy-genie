"""Optional OpenAI-compatible function-calling provider (Gemini by default)."""
import os
import httpx


class ProviderError(Exception):
    pass


class ChatProvider:
    def __init__(self):
        self.key = os.getenv("GENIE_API_KEY") or os.getenv("GEMINI_API_KEY")
        self.base = os.getenv("GENIE_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")
        self.model = os.getenv("GENIE_MODEL", "gemini-3.5-flash-lite")
        self.enabled = bool(self.key)

    async def complete(self, messages, tools):
        # No bearer token, address or confirmation ID is passed to the provider.
        payload = {"model": self.model, "messages": messages, "tools": tools, "tool_choice": "auto",
                   "temperature": 0.2}
        try:
            async with httpx.AsyncClient(timeout=45) as http:
                response = await http.post(self.base + "/chat/completions", json=payload,
                                           headers={"Authorization": "Bearer " + self.key})
                if response.status_code >= 400:
                    raise ProviderError(f"Provider returned HTTP {response.status_code}; check key, model and quota.")
                data = response.json()
                return data["choices"][0]["message"], data.get("usage", {})
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ProviderError("Model provider could not complete the request.") from exc

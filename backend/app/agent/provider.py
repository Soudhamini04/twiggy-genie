"""Optional OpenAI-compatible function-calling provider, with safe diagnostics."""
import asyncio
import logging
import os
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)
DEFAULT_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"


class ProviderError(Exception):
    def __init__(self, message, *, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def provider_error(code, guidance):
    # Never log response bodies, headers, request URLs, prompts or exception text.
    # All code/guidance values are controlled by this adapter.
    log.warning("Genie model provider failure: %s", code)
    return ProviderError(f"Model provider could not complete the request ({code}). {guidance}")


class ChatProvider:
    def __init__(self, *, transport=None):
        self.key = (os.getenv("GENIE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
        self.base = os.getenv("GENIE_BASE_URL", DEFAULT_BASE).strip().rstrip("/")
        self.model = os.getenv("GENIE_MODEL", "gemini-3.5-flash-lite").strip()
        self.enabled = bool(self.key)
        # Direct connection avoids accidental inherited HTTP proxy settings.
        # Opt in explicitly if deployment requires a configured outbound proxy.
        self.trust_env = os.getenv("GENIE_TRUST_ENV", "0") == "1"
        self.transport = transport

    async def complete(self, messages, tools):
        # No bearer token, address or confirmation ID is passed to the provider.
        try:
            parsed = urlsplit(self.base)
            if (parsed.scheme != "https" or not parsed.hostname or
                    parsed.username or parsed.password or parsed.query or parsed.fragment):
                raise ValueError("Invalid provider URL")
        except ValueError:
            raise provider_error("INVALID_BASE_URL", "Set GENIE_BASE_URL to the HTTPS API base, without quotes or query parameters.") from None
        if not self.model:
            raise provider_error("MISSING_MODEL", "Set GENIE_MODEL.") from None
        if not self.enabled:
            raise provider_error("MISSING_KEY", "Set GENIE_API_KEY.") from None

        endpoint = self.base if self.base.endswith("/chat/completions") else self.base + "/chat/completions"
        payload = {"model": self.model, "messages": messages, "temperature": 0.2}
        if tools:
            payload.update({"tools": tools, "tool_choice": "auto"})
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(75.0, connect=15.0),
                                         trust_env=self.trust_env, transport=self.transport,
                                         follow_redirects=False) as http:
                # Retry only a connection-establishment failure, not a read timeout:
                # after sending a POST, the provider might already have billed it.
                for attempt in range(2):
                    try:
                        response = await http.post(endpoint, json=payload,
                                                   headers={"Authorization": "Bearer " + self.key})
                        break
                    except (httpx.ConnectError, httpx.ConnectTimeout):
                        if attempt:
                            raise
                        log.warning("Genie model provider connection retry")
                        await asyncio.sleep(0.5)
        except httpx.ConnectTimeout:
            raise provider_error("CONNECT_TIMEOUT", "The cloud server could not connect to the AI endpoint. Check hosting outbound connectivity.") from None
        except httpx.ConnectError:
            raise provider_error("CONNECT_ERROR", "The cloud server could not establish an HTTPS connection. Check hosting network/DNS/TLS and provider availability.") from None
        except httpx.ReadTimeout:
            raise provider_error("READ_TIMEOUT", "The model did not finish in time. Try a shorter request or a faster supported model.") from None
        except httpx.TimeoutException:
            raise provider_error("NETWORK_TIMEOUT", "The provider request timed out.") from None
        except (httpx.InvalidURL, httpx.UnsupportedProtocol):
            raise provider_error("INVALID_BASE_URL", "Check GENIE_BASE_URL.") from None
        except httpx.HTTPError as exc:
            # Exception class is safe; exception text can contain private headers/URLs.
            raise provider_error(type(exc).__name__, "Check the cloud connection and provider availability.") from None

        if not 200 <= response.status_code < 300:
            log.warning("Genie model provider HTTP status: %d", response.status_code)
            guidance = {
                400: "Check the model and tool-calling API compatibility.",
                401: "Check the API key.",
                403: "Check project/model permissions and provider region restrictions.",
                404: "Check the base URL and model availability.",
                429: "Check API quota, rate limits and billing tier.",
            }.get(response.status_code, "Check provider status and API configuration.")
            raise ProviderError(f"Provider returned HTTP {response.status_code}; {guidance}", status_code=response.status_code)
        try:
            data = response.json()
        except ValueError:
            raise provider_error("NON_JSON_RESPONSE", "The endpoint returned non-JSON data; check GENIE_BASE_URL.") from None
        if not isinstance(data, dict):
            raise provider_error("UNEXPECTED_RESPONSE", "The endpoint did not return a chat-completion object.") from None
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise provider_error("MISSING_CHOICES", "The endpoint returned no chat completion. Check the selected model and API compatibility.") from None
        message = choices[0].get("message")
        if not isinstance(message, dict):
            raise provider_error("INVALID_MESSAGE", "The model returned an unexpected message format.") from None
        usage = data.get("usage")
        return message, usage if isinstance(usage, dict) else {}

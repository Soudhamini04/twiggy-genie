"""Provider errors are actionable and do not disclose raw credentials or payloads."""
import asyncio
import logging

import httpx
import pytest
from app.agent.provider import ChatProvider, ProviderError


def make_provider(monkeypatch, handler):
    monkeypatch.setenv("GENIE_API_KEY","test-secret-never-log")
    monkeypatch.setenv("GENIE_BASE_URL","https://provider.example/v1/")
    monkeypatch.setenv("GENIE_MODEL","test-model")
    return ChatProvider(transport=httpx.MockTransport(handler))


def test_valid_provider_reply(monkeypatch):
    def handler(request):
        assert request.url.path=="/v1/chat/completions"
        assert request.headers["Authorization"]=="Bearer test-secret-never-log"
        return httpx.Response(200,json={"choices":[{"message":{"content":"hello"}}],
                                       "usage":{"prompt_tokens":5,"completion_tokens":1}})
    provider=make_provider(monkeypatch,handler)
    message,usage=asyncio.run(provider.complete([{"role":"user","content":"hi"}],[]))
    assert message["content"]=="hello" and usage["prompt_tokens"]==5


def test_connection_failure_safe_retry(monkeypatch,caplog):
    attempts=[]
    def handler(request):
        attempts.append(1)
        raise httpx.ConnectError("test-secret-never-log",request=request)
    p=make_provider(monkeypatch,handler)
    with caplog.at_level(logging.WARNING), pytest.raises(ProviderError,match="CONNECT_ERROR") as err:
        asyncio.run(p.complete([],[]))
    assert len(attempts)==2
    assert "test-secret-never-log" not in caplog.text+str(err.value)


@pytest.mark.parametrize("http_status,body,code",[
    (200,"not json test-secret-never-log","NON_JSON_RESPONSE"),
    (200,'{"choices":[]}',"MISSING_CHOICES"),
    (429,'{"error":"test-secret-never-log"}',"HTTP 429"),
    (302,'{"error":"test-secret-never-log"}',"HTTP 302"),
])
def test_provider_response_diagnostics(monkeypatch,caplog,http_status,body,code):
    p=make_provider(monkeypatch,lambda r:httpx.Response(http_status,text=body))
    with pytest.raises(ProviderError,match=code) as err:
        asyncio.run(p.complete([],[]))
    assert "test-secret-never-log" not in caplog.text+str(err.value)

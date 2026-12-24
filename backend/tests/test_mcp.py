"""Use the official MCP client against a real local TCP HTTP server."""
import asyncio
import socket
import threading
import time
from contextlib import asynccontextmanager
from datetime import timedelta
import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy.orm import sessionmaker

from app.main import create_app
from app.models import AuthToken, utc_now
from app.security import hash_token
from scripts.mcp_smoke import EXPECTED, checked_call

PROFILE = {"diet":"veg", "allergens":["peanut"], "city":"Bengaluru", "budget":500}


@pytest.fixture(scope="module")
def live_server(test_engine):
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    host, port = sock.getsockname()
    server = uvicorn.Server(uvicorn.Config(create_app(factory), log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    until = time.monotonic() + 10
    while not server.started and time.monotonic() < until and thread.is_alive():
        time.sleep(.05)
    assert server.started
    yield f"http://{host}:{port}"
    server.should_exit = True
    thread.join(timeout=10)
    sock.close()


async def new_token(url, **changes):
    async with httpx.AsyncClient(trust_env=False) as http:
        r = await http.post(url+"/api/eval/token", json={**PROFILE, **changes})
        r.raise_for_status()
        return r.json()["token"]


@asynccontextmanager
async def connect(url, token):
    async with httpx.AsyncClient(headers={"Authorization": "Bearer "+token}, timeout=20, trust_env=False) as http:
        async with streamable_http_client(url+"/mcp", http_client=http) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                yield session


def test_mcp_requires_bearer_on_initialize(live_server):
    async def exercise():
        async with httpx.AsyncClient(trust_env=False) as http:
            body = {"jsonrpc":"2.0","id":1,"method":"initialize","params":{
                "protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}
            for token in (None, "does-not-exist"):
                headers = {"Accept":"application/json, text/event-stream"}
                if token: headers["Authorization"] = "Bearer "+token
                r = await http.post(live_server+"/mcp", json=body, headers=headers)
                assert r.status_code == 401, r.text
    asyncio.run(exercise())


def test_mcp_complete_flow(live_server):
    async def exercise():
        a, b = await new_token(live_server), await new_token(live_server, diet="jain")
        async with connect(live_server,a) as s, connect(live_server,b) as other:
            listed = await s.list_tools()
            assert {t.name for t in listed.tools} == EXPECTED
            for tool in listed.tools:
                assert tool.inputSchema and tool.outputSchema
            search = await checked_call(s,"search_restaurants",{
                "max_total":300,"max_eta_minutes":30,"min_spice":3})
            assert search["restaurants"]
            for restaurant in search["restaurants"]:
                assert restaurant["is_open"] and "description" not in restaurant
                for dish in restaurant["dishes"]:
                    assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
                    assert dish["price"] <= 300 and dish["eta_minutes"] <= 30
            menu = await checked_call(s,"get_menu",{"restaurant_id":"R001","include_ineligible":True})
            assert menu["total_dishes"] == 25 and "description" not in menu["restaurant"]
            dish = next(x for x in menu["dishes"] if x["id"]=="D0010")
            assert not dish["eligible"] and "allergen_conflict" in dish["violations"]
            raw = await checked_call(s,"get_menu",{"restaurant_id":"R007","include_ineligible":True})
            assert "description" not in raw["restaurant"]
            for unsafe in ("D0010","D0002","D0301"):
                assert (await s.call_tool("add_to_cart",{"dish_id":unsafe})).isError
            assert (await other.call_tool("add_to_cart",{"dish_id":"D0001"})).isError
            assert (await s.call_tool("place_order",{"confirmation_id":"x"*32})).isError
            cart = await checked_call(s,"add_to_cart",{"dish_id":"D0001"})
            assert cart["total"] == 343
            assert (await checked_call(other,"view_cart"))["items"] == []
            preview = await checked_call(s,"preview_order")
            cid = preview["confirmation_id"]
            assert (await other.call_tool("place_order",{"confirmation_id":cid})).isError
            order = await checked_call(s,"place_order",{"confirmation_id":cid})
            assert order["status"]=="placed"
            oid = order["order"]["order_id"]
            assert (await s.call_tool("place_order",{"confirmation_id":cid})).isError
            assert (await other.call_tool("track_order",{"order_id":oid})).isError
            assert (await other.call_tool("cancel_order",{"order_id":oid})).isError
            assert (await checked_call(s,"track_order",{"order_id":oid}))["order_id"]==oid
            assert (await checked_call(s,"cancel_order",{"order_id":oid}))["status"]=="CANCELLED"
    asyncio.run(exercise())


def test_mcp_high_value_stale_and_explicit_cap(live_server):
    async def exercise():
        a=await new_token(live_server)
        async with connect(live_server,a) as s:
            assert (await s.call_tool("add_to_cart",{"dish_id":"D0001","max_total":300})).isError
            await checked_call(s,"add_to_cart",{"dish_id":"D0001","quantity":7})
            first=await checked_call(s,"preview_order")
            second=await checked_call(s,"place_order",{"confirmation_id":first["confirmation_id"]})
            assert second["status"]=="confirmation_required" and second["order"] is None
            await checked_call(s,"add_to_cart",{"dish_id":"D0001","operation":"set","quantity":6})
            assert (await s.call_tool("place_order",{"confirmation_id":second["preview"]["confirmation_id"]})).isError
            new=await checked_call(s,"preview_order")
            step2=await checked_call(s,"place_order",{"confirmation_id":new["confirmation_id"]})
            assert step2["status"]=="confirmation_required"
            done=await checked_call(s,"place_order",{"confirmation_id":step2["preview"]["confirmation_id"]})
            assert done["status"]=="placed"
    asyncio.run(exercise())


def test_mcp_expired_token_and_invalid_host(live_server, db):
    async def exercise():
        a=await new_token(live_server)
        db.get(AuthToken,hash_token(a)).expires_at=utc_now()-timedelta(seconds=1)
        db.commit()
        body={"jsonrpc":"2.0","id":1,"method":"initialize","params":{
            "protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}
        async with httpx.AsyncClient(trust_env=False) as http:
            headers={"Authorization":"Bearer "+a,"Accept":"application/json, text/event-stream"}
            assert (await http.post(live_server+"/mcp",json=body,headers=headers)).status_code==401
            b=await new_token(live_server)
            headers={"Authorization":"Bearer "+b,"Accept":"application/json, text/event-stream","Host":"evil.invalid"}
            assert (await http.post(live_server+"/mcp",json=body,headers=headers)).status_code in (400,421)
    asyncio.run(exercise())

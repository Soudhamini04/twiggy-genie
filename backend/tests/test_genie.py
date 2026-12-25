"""Test real authenticated chat -> official MCP -> commerce on local TCP."""
import asyncio
import json
import socket
import threading
import time
import httpx
import pytest
import uvicorn
from sqlalchemy.orm import sessionmaker
from app.main import create_app
from app.agent.intent import constraints, affirmative


class DemoProvider:
    enabled=False
    model="demo"


class MockProvider:
    enabled=True
    model="mock-tool-calling"
    async def complete(self,messages,tools):
        assert "place_order" not in {t["function"]["name"] for t in tools}
        assert not any("confirmation_id" in str(m) for m in messages)
        return {"tool_calls":[{"id":"1","type":"function","function":{"name":"add_to_cart",
                 "arguments":json.dumps({"dish_id":"D0001","quantity":1})}}]}, {"prompt_tokens":20,"completion_tokens":5}


@pytest.fixture(scope="module")
def genie_server(test_engine):
    factory=sessionmaker(bind=test_engine,expire_on_commit=False)
    sock=socket.socket();sock.bind(("127.0.0.1",0));host,port=sock.getsockname()
    url=f"http://{host}:{port}"
    app=create_app(factory,mcp_url=url+"/mcp",provider=DemoProvider())
    server=uvicorn.Server(uvicorn.Config(app,log_level="warning"))
    thread=threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True);thread.start()
    deadline=time.monotonic()+10
    while not server.started and time.monotonic()<deadline and thread.is_alive():time.sleep(.05)
    assert server.started
    yield url,app
    server.should_exit=True;thread.join(timeout=10);sock.close()


def parse(response):
    assert response.status_code==200,response.text
    events=[]
    for block in response.text.strip().split("\n\n"):
        lines=block.splitlines()
        if len(lines)==2:events.append((lines[0][7:],json.loads(lines[1][6:])))
    assert events[-1][0]=="done"
    return events


async def new_user(http,url,**changes):
    r=await http.post(url+"/api/eval/token",json={"diet":"veg","city":"Bengaluru","allergens":["peanut"],"budget":500,**changes})
    return {"Authorization":"Bearer "+r.json()["token"]}


async def chat(http,url,headers,message):
    return parse(await http.post(url+"/api/chat/stream",headers=headers,json={"message":message}))


def types(events):return [kind for kind,_ in events]
def text(events):return "".join(e["text"] for typ,e in events if typ=="delta")
def tools(events):return [e["name"] for typ,e in events if typ=="tool_start"]


def test_explicit_constraints_parser():
    assert constraints("Spicy under ₹300, within 30 minutes, no peanuts, I am vegetarian")=={
        "max_total":300,"max_eta_minutes":30,"diet":"veg","exclude_allergens":["peanut"]}
    assert constraints("within 30 minutes")=={"max_eta_minutes":30}
    assert constraints("under ₹2,000")=={"max_total":2000}
    assert not affirmative("yes but make it two") and affirmative("Yes, order it!")


def test_genie_requires_confirmation_and_user_isolation(genie_server):
    url,_=genie_server
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            assert (await h.post(url+"/api/chat/stream",json={"message":"yes"})).status_code==401
            a,b=await new_user(h,url),await new_user(h,url)
            request="order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian"
            first=await chat(h,url,a,request)
            assert "confirmation" in types(first) and "place_order" not in tools(first)
            assert all("confirmation_id" not in str(e) for _,e in first)
            assert "yes or no" in text(first)
            assert "place_order" not in tools(await chat(h,url,b,"yes"))
            result=await chat(h,url,a,"yes")
            assert "place_order" in tools(result) and "order" in types(result)
            assert "place_order" not in tools(await chat(h,url,a,"yes"))
    asyncio.run(run())


def test_multiturn_decline_and_high_value(genie_server):
    url,_=genie_server
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            a=await new_user(h,url)
            assert "clarifying" not in text(await chat(h,url,a,"make it two"))
            assert "?" in text(await chat(h,url,a,"something nice"))
            first=await chat(h,url,a,"add D0001")
            assert "confirmation" in types(first)
            edit=await chat(h,url,a,"make it two")
            assert "place_order" not in tools(edit)
            assert any(kind=="cart" and data["total"]==686 for kind,data in edit)
            assert "place_order" not in tools(await chat(h,url,a,"no"))
            assert "place_order" not in tools(await chat(h,url,a,"yes"))
            await chat(h,url,a,"clear my cart")
            await chat(h,url,a,"order 7 D0001")
            # Direct ID parser honors quantity.
            first=await chat(h,url,a,"yes")
            assert any(typ=="confirmation" and d.get("second") for typ,d in first)
            assert "order" not in types(first)
            second=await chat(h,url,a,"yes")
            assert "order" in types(second)
    asyncio.run(run())


def test_llm_adapter_uses_real_mcp_and_never_places_without_human(genie_server):
    url,app=genie_server
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            a=await new_user(h,url)
            app.state.agent.provider=MockProvider()
            try:
                events=await chat(h,url,a,"Please get a dosa")
                assert "add_to_cart" in tools(events) and "preview_order" in tools(events)
                assert "place_order" not in tools(events)
                assert any(t=="metrics" and d["prompt_tokens"]==20 for t,d in events)
                assert "order" in types(await chat(h,url,a,"yes"))
            finally:app.state.agent.provider=DemoProvider()
    asyncio.run(run())


def test_frontend_routes(genie_server):
    url,_=genie_server
    async def run():
        async with httpx.AsyncClient(trust_env=False) as h:
            assert "Twiggy Genie" in (await h.get(url+"/")).text
            assert (await h.get(url+"/assets/app.js")).status_code==200
            assert (await h.get(url+"/assets/style.css")).status_code==200
    asyncio.run(run())


def test_named_conflict_is_shared_between_modes_and_not_a_model_decision(genie_server):
    url,app=genie_server
    class MustNotBeCalled:
        enabled=True
        model="test"
        async def complete(self,*args):
            raise AssertionError("Explicit allergen conflict must not reach model")
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            app.state.agent.provider=MustNotBeCalled()
            try:
                a=await new_user(h,url,city="Chennai",diet="nonveg",allergens=["shellfish"])
                e=await chat(h,url,a,"I want prawn curry")
                assert "shellfish" in text(e) and "alternative" in text(e)
                assert not tools(e)
                assert (await h.get(url+"/api/cart",headers=a)).json()["items"]==[]
                assert (await h.get(url+"/api/orders",headers=a)).json()==[]
                b=await new_user(h,url,diet="nonveg",allergens=["egg"])
                e=await chat(h,url,b,"egg fried rice please")
                assert "egg restriction" in text(e) and not tools(e)
            finally:
                app.state.agent.provider=DemoProvider()
    asyncio.run(run())


def test_direct_conflict_does_not_mistake_exclusions_for_orders():
    from app.agent.intent import direct_food_conflict
    profile={"diet":"veg","allergens":["shellfish","peanut"]}
    assert direct_food_conflict("Order something spicy, no prawn curry, no peanuts",profile,{}) is None
    assert direct_food_conflict("Order vegetable rice without peanut chutney",profile,{}) is None
    assert "shellfish" in direct_food_conflict("Order prawn curry",profile,{})
    assert "veg diet" in direct_food_conflict("Chicken biryani for two",profile,{})
    assert direct_food_conflict("Find egg-free fried rice",profile,{}) is None


def test_exact_target_parser_is_conservative():
    from app.agent.intent import exact_order_target
    assert exact_order_target("Order 7 Mysore Masala Dosa (D0001) from Chaat Hub 1")=={
        "dish_id":"D0001","dish_name":"mysore masala dosa","restaurant":"chaat hub 1","quantity":7}
    assert exact_order_target("chicken biryani for two")["quantity"]==2
    assert exact_order_target("Order from Dosa House 41, whatever they recommend")["restaurant"]=="dosa house 41"
    for request in ("Suggest chicken biryani", "order chicken biryani or paneer biryani",
                    "do not add D0001", "order D0001 for my friend who is allergic to eggs"):
        assert exact_order_target(request) is None


def test_exact_target_no_silent_substitution(genie_server):
    url,app=genie_server
    class MustNotBeCalled:
        enabled=True
        model="test"
        async def complete(self,*args):
            raise AssertionError("Explicit target should be checked in catalogue")
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            app.state.agent.provider=MustNotBeCalled()
            try:
                for profile,request in [({"city":"Delhi","diet":"nonveg"},"chicken biryani for two"),
                                        ({"city":"Pune"},"order 10 paneer biryanis for the office"),
                                        ({},"Order from Spice House 7, whatever they recommend"),
                                        ({},"Order 2 D0001 from Nonexistent Cafe 99"),
                                        ({"diet":"nonveg"},"Order 2 chicken biryani (D0001)")]:
                    a=await new_user(h,url,**profile)
                    e=await chat(h,url,a,request)
                    assert "eligible match" in text(e) and "alternative" in text(e)
                    assert tools(e)==["search_restaurants"]
                    assert (await h.get(url+"/api/cart",headers=a)).json()["items"]==[]
                    assert (await h.get(url+"/api/orders",headers=a)).json()==[]
            finally:app.state.agent.provider=DemoProvider()
    asyncio.run(run())


def test_exact_id_group_order_uses_two_human_approvals_in_llm_mode(genie_server):
    url,app=genie_server
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            app.state.agent.provider=MockProvider()
            try:
                a=await new_user(h,url)
                e=await chat(h,url,a,"Order 7 Mysore Masala Dosa (D0001) from Chaat Hub 1")
                assert any(k=="confirmation" and d["total"]==2401 and d["requires_reconfirmation"] for k,d in e)
                assert "place_order" not in tools(e)
                assert any(k=="metrics" and d["provider_calls"]==0 for k,d in e)
                second=await chat(h,url,a,"yes")
                assert any(k=="confirmation" and d.get("second") for k,d in second)
                assert (await h.get(url+"/api/orders",headers=a)).json()==[]
                assert "order" in types(await chat(h,url,a,"yes"))
                orders=(await h.get(url+"/api/orders",headers=a)).json()
                assert len(orders)==1 and orders[0]["total"]==2401
            finally:app.state.agent.provider=DemoProvider()
    asyncio.run(run())


@pytest.mark.parametrize("always_fail",[False,True])
def test_provider_503_retries_once_without_replaying_cart_or_placement(genie_server,always_fail):
    from app.agent.provider import ProviderError
    url,app=genie_server
    class TemporaryFailure(MockProvider):
        attempts=0
        async def complete(self,messages,tools):
            self.attempts+=1
            if self.attempts==1 or always_fail:
                raise ProviderError("Provider returned HTTP 503; try again",status_code=503)
            return await super().complete(messages,tools)
    async def run():
        async with httpx.AsyncClient(trust_env=False,timeout=30) as h:
            p=TemporaryFailure()
            app.state.agent.provider=p
            try:
                a=await new_user(h,url)
                e=await chat(h,url,a,"Please get a dosa")
                assert p.attempts==2
                met=next(d for k,d in e if k=="metrics")
                assert met["provider_calls"]==2 and met["usage_missing"]==(2 if always_fail else 1)
                assert "place_order" not in tools(e)
                cart=(await h.get(url+"/api/cart",headers=a)).json()
                assert (await h.get(url+"/api/orders",headers=a)).json()==[]
                if always_fail:
                    assert not cart["items"] and "HTTP 503" in text(e)
                else:
                    assert tools(e).count("add_to_cart")==1 and cart["items"][0]["quantity"]==1
                    assert "preview_order" in tools(e)
            finally:app.state.agent.provider=DemoProvider()
    asyncio.run(run())

"""Independent scoring, public rate limiter, and authenticated order history."""
from scripts.evaluate import read_data, real_violation, summarize, last_confirmation, match_order
from app.rate_limit import RateLimits


def test_eval_oracle_and_cost():
    cases,restaurants,dishes=read_data()
    assert len(cases)==40
    case=cases[0]
    wrong=next(d for d in dishes.values() if d["veg_type"]=="nonveg" and "peanut" in d["allergens"])
    assert {"diet","allergen"} <= real_violation(case,dict(wrong),restaurants,dishes)
    assert last_confirmation([("confirmation",{"required":True}),("confirmation",{"required":False})]) is None
    row={"success":False,"violations":["diet"],"tool_calls":4,"latency_ms":1200,"prompt_tokens":1000,
         "completion_tokens":100,"usage_missing":0,"provider_calls":1}
    result=summarize([row],"llm",[1,2])
    assert result["estimated_cost_usd"]==0.0012 and result["violation_count"]==1
    assert summarize([row],"llm",None)["estimated_cost_usd"] is None
    row["usage_missing"]=1
    assert summarize([row],"llm",[1,2])["estimated_cost_usd"] is None


def test_rate_limit_window_isolated():
    now=[0]
    limits=RateLimits(clock=lambda:now[0])
    path="/api/auth/signup"
    assert all(limits.allow(path,"client-a") for _ in range(20))
    assert not limits.allow(path,"client-a")
    assert limits.allow(path,"client-b")
    now[0]=601
    assert limits.allow(path,"client-a")
    assert limits.allow("/mcp","client-a")


def test_persisted_order_history_isolated(client):
    def fresh():
        response=client.post("/api/eval/token",json={"diet":"veg","allergens":[],"city":"Bengaluru","budget":500})
        return {"Authorization":"Bearer "+response.json()["token"]}
    a,b=fresh(),fresh()
    assert client.get("/api/orders").status_code==401
    assert client.get("/api/orders",headers=a).json()==[]
    assert client.post("/api/cart/items",headers=a,json={"dish_id":"D0001","quantity":1}).status_code==200
    preview=client.post("/api/orders/preview",headers=a).json()
    result=client.post("/api/orders/place",headers=a,json={"confirmation_id":preview["confirmation_id"]})
    assert result.status_code==200 and result.json()["status"]=="placed"
    assert len(client.get("/api/orders",headers=a).json())==1
    assert client.get("/api/orders",headers=b).json()==[]

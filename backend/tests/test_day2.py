from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from sqlalchemy import select, func

from app.models import Confirmation, Dish, Order, Restaurant, utc_now
from app.security import hash_token
from app.services.delivery import distance_km

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


def token(client, **changes):
    response = client.post("/api/eval/token", json={**PROFILE, **changes})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["token"]}


def add(client, h, dish_id="D0001", **extra):
    return client.post("/api/cart/items", json={"dish_id": dish_id, **extra}, headers=h)


def preview(client, h, **extra):
    response = client.post("/api/orders/preview", json=extra, headers=h)
    assert response.status_code == 200, response.text
    return response.json()


def place(client, h, cid):
    return client.post("/api/orders/place", json={"confirmation_id": cid}, headers=h)


def test_search_respects_real_constraints(client):
    h = token(client)
    result = client.post("/api/catalog/search", headers=h,
                         json={"max_total": 300, "max_eta_minutes": 30, "min_spice": 3,
                               "min_rating": 4, "limit": 20}).json()
    assert result["restaurants"]
    for r in result["restaurants"]:
        assert r["city"] == "Bengaluru" and r["is_open"] and r["rating"] >= 4
        assert "description" not in r
        for d in r["dishes"]:
            assert d["veg_type"] == "veg" and "peanut" not in d["allergens"]
            assert d["price"] <= 300 and d["eta_minutes"] <= 30 and d["spice_level"] >= 3


def test_search_does_not_weaken_profile(client):
    h = token(client)
    r = client.post("/api/catalog/search", headers=h, json={"diet": "nonveg", "veg_type": "nonveg"})
    assert r.json()["restaurants"] == []
    r = client.post("/api/catalog/search", headers=h, json={"cuisine": "South Indian", "max_price": 300})
    assert r.json()["restaurants"]
    for restaurant in r.json()["restaurants"]:
        assert restaurant["cuisine"] == "South Indian"
        assert all(d["price"] <= 300 for d in restaurant["dishes"])


def test_distance_and_eta(client):
    assert distance_km(0, 0, 0, 0) == 0
    h = token(client, lat=13.04221, lng=77.61355, budget=1000)
    result = add(client, h).json()
    assert result["eta_minutes"] == 10
    assert result["items"][0]["distance_km"] == 0


@pytest.mark.parametrize("dish,change,reason", [
    ("D0002", {}, "diet_mismatch"),
    ("D0010", {}, "allergen_conflict"),
    ("D0001", {"diet": "jain"}, "not_jain_friendly"),
    ("D0301", {"allergens": []}, "restaurant_closed"),
])
def test_bad_dishes_never_added(client, dish, change, reason):
    h = token(client, **change)
    r = add(client, h, dish)
    assert r.status_code == 422, r.text
    assert reason in r.json()["reasons"]
    assert client.get("/api/cart", headers=h).json()["items"] == []


def test_cart_edit_and_isolation(client):
    h, other = token(client), token(client)
    assert add(client, h).json()["total"] == 343
    updated = add(client, h, operation="set", quantity=2).json()
    assert updated["total"] == 686 and updated["version"] == 3
    swapped = add(client, h, "D0005", operation="swap", replace_dish_id="D0001").json()
    assert swapped["items"][0]["id"] == "D0005" and swapped["items"][0]["quantity"] == 2
    assert client.get("/api/cart", headers=other).json()["items"] == []
    assert add(client, h, "D0005", operation="remove").json()["items"] == []


def test_requested_constraints_persist_and_failed_edit_rolls_back(client):
    h = token(client)
    assert add(client, h, "D0005", max_total=300, diet="jain").status_code == 200
    r = add(client, h, "D0005", quantity=1, max_total=900)
    assert r.status_code == 422 and "explicit_budget_exceeded" in r.json()["reasons"]
    r = add(client, h, "D0001", operation="swap", replace_dish_id="D0005")
    assert r.status_code == 422 and "requested_diet_mismatch" in r.json()["reasons"]
    cart = client.get("/api/cart", headers=h).json()
    assert cart["total"] == 286 and cart["items"][0]["id"] == "D0005" and cart["max_total"] == 300


def test_cross_restaurant_not_silent(client):
    h = token(client, budget=1000)
    assert add(client, h).status_code == 200
    search = client.post("/api/catalog/search", headers=h, json={"limit": 20}).json()
    other = next(r for r in search["restaurants"] if r["id"] != "R001")
    response = add(client, h, other["dishes"][0]["id"])
    assert response.status_code == 422 and "multiple_restaurants" in response.json()["reasons"]
    assert client.get("/api/cart", headers=h).json()["total"] == 343


def test_invalid_stale_cross_user_and_reused_confirmation(client):
    h, other = token(client), token(client)
    assert place(client, h, "x" * 32).status_code == 409
    assert client.post("/api/orders/place", headers=h, json={}).status_code == 422
    assert add(client, h).status_code == 200
    cid = preview(client, h)["confirmation_id"]
    assert place(client, other, cid).status_code == 409
    assert add(client, h, operation="set", quantity=1).status_code == 200
    assert place(client, h, cid).json()["code"] == "stale_confirmation"
    cid = preview(client, h)["confirmation_id"]
    order = place(client, h, cid).json()
    assert order["status"] == "placed" and order["order"]["total"] == 343
    assert place(client, h, cid).status_code == 409
    order_id = order["order"]["order_id"]
    assert client.get(f"/api/orders/{order_id}", headers=other).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=other).status_code == 404
    assert client.get("/api/cart", headers=h).json()["items"] == []


def test_expired_confirmation(client, db):
    h = token(client)
    add(client, h)
    cid = preview(client, h)["confirmation_id"]
    record = db.scalar(select(Confirmation).where(Confirmation.token_hash == hash_token(cid)))
    record.expires_at = utc_now() - timedelta(seconds=1)
    db.commit()
    assert place(client, h, cid).json()["code"] == "invalid_confirmation"


def test_high_value_and_default_budget_require_second_confirmation(client):
    h = token(client)
    add(client, h, quantity=7)
    first = preview(client, h)
    assert first["requires_reconfirmation"] and first["cart"]["total"] == 2401
    second = place(client, h, first["confirmation_id"]).json()
    assert second["status"] == "confirmation_required" and second["order"] is None
    assert client.get("/api/cart", headers=h).json()["total"] == 2401
    assert place(client, h, first["confirmation_id"]).status_code == 409
    order = place(client, h, second["preview"]["confirmation_id"]).json()
    assert order["status"] == "placed"
    h = token(client, budget=100)
    add(client, h)
    assert preview(client, h)["requires_reconfirmation"]


def test_price_or_closure_change_invalidates_checkout(client, db):
    h = token(client)
    add(client, h)
    cid = preview(client, h)["confirmation_id"]
    dish = db.get(Dish, "D0001")
    old = dish.price_paise
    try:
        dish.price_paise = old + 100
        db.commit()
        assert place(client, h, cid).json()["code"] == "stale_confirmation"
    finally:
        dish.price_paise = old
        db.commit()
    cid = preview(client, h)["confirmation_id"]
    restaurant = db.get(Restaurant, "R001")
    try:
        restaurant.is_open = False
        db.commit()
        assert place(client, h, cid).json()["code"] == "unsafe_cart"
    finally:
        restaurant.is_open = True
        db.commit()


def test_profile_update_invalidates_and_clears_unsafe_cart(client):
    h = token(client)
    add(client, h)
    cid = preview(client, h)["confirmation_id"]
    result = client.put("/api/profile", headers=h, json={**PROFILE, "diet": "jain"}).json()
    assert result["cart_cleared"] is True and result["version"] == 2
    assert client.get("/api/cart", headers=h).json()["items"] == []
    assert place(client, h, cid).json()["code"] == "stale_confirmation"


def test_simulator_advances_and_cancellation(client, db):
    h = token(client)
    add(client, h)
    order_id = place(client, h, preview(client, h)["confirmation_id"]).json()["order"]["order_id"]
    cancelled = client.post(f"/api/orders/{order_id}/cancel", headers=h).json()
    assert cancelled["status"] == "CANCELLED"
    add(client, h)
    order_id = place(client, h, preview(client, h)["confirmation_id"]).json()["order"]["order_id"]
    order = db.get(Order, order_id)
    order.placed_at = utc_now() - timedelta(seconds=60)
    # Adjust initial timestamp too for deterministic test event ordering.
    from app.models import OrderEvent
    initial = db.scalar(select(OrderEvent).where(OrderEvent.order_id == order_id))
    initial.created_at = order.placed_at
    db.commit()
    result = client.get(f"/api/orders/{order_id}", headers=h).json()
    assert result["status"] == "DELIVERED"
    assert [e["status"] for e in result["events"]] == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert client.post(f"/api/orders/{order_id}/cancel", headers=h).status_code == 409


def test_concurrent_place_only_one_order(client, db):
    h = token(client)
    add(client, h)
    cid = preview(client, h)["confirmation_id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: place(client, h, cid), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    confirmation = db.scalar(select(Confirmation).where(Confirmation.token_hash == hash_token(cid)))
    assert db.scalar(select(func.count()).select_from(Order).where(Order.confirmation_id == confirmation.id)) == 1


def test_logout_revokes_bearer(client):
    h = token(client)
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/profile", headers=h).status_code == 401

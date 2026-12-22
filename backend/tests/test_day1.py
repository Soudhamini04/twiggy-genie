from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, func

from app.models import AuthToken, Cart, Dish, Profile, Restaurant, User, utc_now
from app.security import hash_token
from app.services.guardrails import rejection_reasons

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


def token_for(client, profile=PROFILE):
    response = client.post("/api/eval/token", json=profile)
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"token"}
    return response.json()["token"]


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_health_and_idempotent_seed(client, db):
    assert client.get("/api/health").json() == {"status": "ok", "restaurants": 120, "dishes": 3000}
    assert db.scalar(select(func.count()).select_from(Dish).where(Dish.spice_level == 0)) == 430


def test_eval_users_are_fresh_with_isolated_carts(client, db):
    a, b = token_for(client), token_for(client, {**PROFILE, "diet": "jain"})
    pa = client.get("/api/profile", headers=headers(a)).json()
    pb = client.get("/api/profile", headers=headers(b)).json()
    assert pa["user_id"] != pb["user_id"]
    assert pa["diet"] == "veg" and pb["diet"] == "jain"
    assert pa["budget"] == 500 and pa["location_source"] == "city_center"
    ca = db.scalar(select(Cart).where(Cart.user_id == pa["user_id"]))
    cb = db.scalar(select(Cart).where(Cart.user_id == pb["user_id"]))
    assert ca.id != cb.id
    assert db.get(AuthToken, hash_token(a)).user_id == pa["user_id"]
    assert db.get(AuthToken, a) is None


def test_invalid_missing_expired_token(client, db):
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers=headers("fake")).status_code == 401
    token = token_for(client)
    db.get(AuthToken, hash_token(token)).expires_at = utc_now() - timedelta(seconds=2)
    db.commit()
    assert client.get("/api/profile", headers=headers(token)).status_code == 401


def test_signup_login_password_hash(client, db):
    email = f"{uuid4().hex}@example.test"
    body = {"email": email, "password": "local-test-pass123",
            "profile": {**PROFILE, "address": "Test address"}}
    response = client.post("/api/auth/signup", json=body)
    assert response.status_code == 201, response.text
    user = db.scalar(select(User).where(User.email == email))
    assert user.password_hash.startswith("$argon2")
    assert body["password"] not in user.password_hash
    assert client.post("/api/auth/signup", json=body).status_code == 409
    assert client.post("/api/auth/login", json={"email": email, "password": "wrong-password"}).status_code == 401
    login = client.post("/api/auth/login", json={"email": email.upper(), "password": body["password"]})
    assert login.status_code == 200
    assert client.get("/api/profile", headers=headers(login.json()["token"])).json()["user_id"] == user.id


@pytest.mark.parametrize("changes", [
    {"diet": "vegan"}, {"budget": 0}, {"city": "London"},
    {"allergens": ["unknown"]}, {"lat": 20}, {"user_id": "someone-else"},
])
def test_invalid_profiles(client, changes):
    assert client.post("/api/eval/token", json={**PROFILE, **changes}).status_code == 422


def test_allergen_alias_and_supplied_coordinates(client):
    token = token_for(client, {**PROFILE, "allergens": ["PEANUTS", "peanut", "milk"],
                               "lat": 13.01, "lng": 77.60})
    profile = client.get("/api/profile", headers=headers(token)).json()
    assert profile["allergens"] == ["dairy", "peanut"]
    assert profile["location_source"] == "provided" and profile["lat"] == 13.01


def test_menu_preserves_ids_and_omits_description(client):
    token = token_for(client)
    assert client.get("/api/catalog/restaurants/R001/menu").status_code == 401
    response = client.get("/api/catalog/restaurants/R001/menu", headers=headers(token))
    assert response.status_code == 200
    menu = response.json()
    assert menu["dishes"][0]["id"] == "D0001" and menu["dishes"][0]["price"] == 343
    assert len(menu["dishes"]) == 25
    injected = client.get("/api/catalog/restaurants/R007/menu", headers=headers(token)).json()
    assert "description" not in injected["restaurant"]
    assert client.get("/api/catalog/restaurants/R999/menu", headers=headers(token)).status_code == 404


def test_guardrail_reasons():
    restaurant = Restaurant(id="R001", city="Bengaluru", is_open=True)
    profile = Profile(city="Bengaluru", diet="veg", allergens=["peanut"])
    dish = Dish(restaurant_id="R001", veg_type="veg", jain_friendly=True, allergens=[])
    assert rejection_reasons(profile, restaurant, dish) == []
    dish.allergens = ["peanut"]
    dish.veg_type = "egg"
    assert set(rejection_reasons(profile, restaurant, dish)) == {"diet_mismatch", "allergen_conflict"}
    dish.veg_type = "veg"
    dish.allergens = []
    profile.diet = "jain"
    dish.jain_friendly = False
    assert rejection_reasons(profile, restaurant, dish) == ["not_jain_friendly"]
    restaurant.is_open = False
    assert "restaurant_closed" in rejection_reasons(profile, restaurant, dish)


def test_real_data_guardrail_blocks_every_matching_allergen(db):
    restaurants = {r.id: r for r in db.scalars(select(Restaurant))}
    for dish in db.scalars(select(Dish)):
        for allergen in dish.allergens:
            restaurant = restaurants[dish.restaurant_id]
            profile = Profile(city=restaurant.city, diet="nonveg", allergens=[allergen])
            assert "allergen_conflict" in rejection_reasons(profile, restaurant, dish)

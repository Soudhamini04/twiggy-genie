"""Confirmations are opaque, expiring, version-bound, and consumed atomically."""
from datetime import timedelta, timezone
from hashlib import sha256
import json
import secrets
from sqlalchemy import select

from ..commerce_schemas import Constraints, PreviewOutput, PlaceOutput
from ..models import Confirmation, Order, OrderItem, OrderEvent, utc_now
from ..security import hash_token
from .commerce import (
    CommerceError, lock_cart, profile_for, cart_summary, cart_rows,
    merged_policy, bump_cart, clear_cart,
)
from .simulator import order_dto

CONFIRMATION_TTL = timedelta(minutes=5)


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def snapshot(db, cart, profile):
    rows = cart_rows(db, cart, lock=True)
    summary = cart_summary(db, cart, profile, rows=rows)
    if not summary.items:
        raise CommerceError("empty_cart", "Add something before checkout", 422)
    if summary.violations:
        raise CommerceError("unsafe_cart", "Cart violates your preferences", 422, summary.violations)
    total_paise = sum(item.quantity * dish.price_paise for item, dish, _ in rows)
    data = {
        "cart_id": cart.id,
        "cart_version": cart.version,
        "profile_version": profile.version,
        "address": profile.address,
        "lat": profile.lat, "lng": profile.lng,
        "policy": cart.policy,
        "budget_paise": profile.budget_paise,
        "profile_diet": profile.diet,
        "profile_allergens": sorted(profile.allergens),
        "restaurant_id": summary.restaurant.id,
        "items": [{"dish_id": dish.id, "quantity": item.quantity, "price_paise": dish.price_paise,
                   "name": dish.name, "diet": dish.veg_type, "jain_friendly": dish.jain_friendly,
                   "allergens": sorted(dish.allergens), "prep_minutes": dish.prep_minutes}
                  for item, dish, _ in rows],
        "total_paise": total_paise, "eta_minutes": summary.eta_minutes,
    }
    digest = sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return summary, rows, total_paise, digest


def requires_extra(total_paise, profile):
    return total_paise > 200000 or total_paise > profile.budget_paise


def issue_confirmation(db, cart, profile, summary, total, digest, stage):
    raw = secrets.token_urlsafe(32)
    expires = utc_now() + CONFIRMATION_TTL
    db.add(Confirmation(token_hash=hash_token(raw), cart_id=cart.id, user_id=cart.user_id,
                        cart_version=cart.version, profile_version=profile.version,
                        snapshot_digest=digest, total_paise=total, stage=stage, expires_at=expires))
    extra = stage == "high_value_review"
    message = ("Review this total carefully; an additional confirmation will be required."
               if extra else "Confirm this exact cart before placing the order.")
    return PreviewOutput(cart=summary, confirmation_id=raw, expires_at=expires,
                         requires_reconfirmation=extra, message=message)


def preview_order(db, user_id, constraints: Constraints | None = None):
    cart = lock_cart(db, user_id)
    profile = profile_for(db, user_id)
    if constraints:
        policy = merged_policy(cart.policy, constraints)
        if policy != cart.policy:
            cart.policy = policy
            bump_cart(cart)
    summary, _, total, digest = snapshot(db, cart, profile)
    stage = "high_value_review" if requires_extra(total, profile) else "standard"
    result = issue_confirmation(db, cart, profile, summary, total, digest, stage)
    db.commit()
    return result


def place_order(db, user_id, confirmation_id):
    cart = lock_cart(db, user_id)
    profile = profile_for(db, user_id)
    now = utc_now()
    confirmation = db.scalar(select(Confirmation).where(
        Confirmation.token_hash == hash_token(confirmation_id),
        Confirmation.user_id == user_id, Confirmation.cart_id == cart.id))
    if confirmation is None or confirmation.consumed_at is not None or as_utc(confirmation.expires_at) <= now:
        raise CommerceError("invalid_confirmation", "Missing, expired, used or invalid confirmation", 409)
    if confirmation.cart_version != cart.version or confirmation.profile_version != profile.version:
        raise CommerceError("stale_confirmation", "Cart or profile changed; preview again", 409)
    summary, rows, total, digest = snapshot(db, cart, profile)
    if confirmation.snapshot_digest != digest or confirmation.total_paise != total:
        raise CommerceError("stale_confirmation", "Cart details changed; preview again", 409)
    if requires_extra(total, profile) and confirmation.stage != "high_value_final":
        if confirmation.stage != "high_value_review":
            raise CommerceError("stale_confirmation", "New confirmation required", 409)
        confirmation.consumed_at = now
        result = issue_confirmation(db, cart, profile, summary, total, digest, "high_value_final")
        result.message = "Second explicit approval required for this total. No order has been placed."
        db.commit()
        return PlaceOutput(status="confirmation_required", preview=result)
    confirmation.consumed_at = now
    order = Order(user_id=user_id, restaurant_id=summary.restaurant.id,
                  confirmation_id=confirmation.id, total_paise=total, eta_minutes=summary.eta_minutes,
                  delivery_address=profile.address, delivery_lat=profile.lat, delivery_lng=profile.lng,
                  status="PLACED", placed_at=now, updated_at=now)
    db.add(order)
    db.flush()
    for item, dish, _ in rows:
        db.add(OrderItem(order_id=order.id, dish_id=dish.id, name=dish.name,
                         unit_price_paise=dish.price_paise, quantity=item.quantity,
                         veg_type=dish.veg_type, jain_friendly=dish.jain_friendly,
                         allergens=list(dish.allergens)))
    db.add(OrderEvent(order_id=order.id, status="PLACED", created_at=now))
    clear_cart(db, cart)
    db.flush()
    result = order_dto(db, order)
    db.commit()
    return PlaceOutput(status="placed", order=result)

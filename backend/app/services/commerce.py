"""Commerce domain: pure catalogue filters and transaction-safe per-user carts."""
from sqlalchemy import select, update, delete
from sqlalchemy.orm import Session

from ..commerce_schemas import (
    SearchInput, SearchOutput, RestaurantMatch, DishMatch, CartMutation, CartOutput, CartLine,
    SafeMenuOutput, MenuDish, Constraints,
)
from ..models import Cart, CartItem, Dish, Profile, Restaurant, utc_now
from ..schemas import RestaurantOutput
from .delivery import delivery_eta
from .guardrails import rejection_reasons


class CommerceError(Exception):
    def __init__(self, code, message, status=409, reasons=None):
        self.code, self.message, self.status = code, message, status
        self.reasons = reasons or []
        super().__init__(message)


def profile_for(db, user_id):
    return db.get(Profile, user_id, populate_existing=True)


def restaurant_dto(r):
    # Deliberately exclude restaurant.description: catalogue text is untrusted.
    return RestaurantOutput(id=r.id, name=r.name, city=r.city, cuisine=r.cuisine,
                            rating=r.rating, is_open=r.is_open, open_hours=r.open_hours)


def dish_dto(d, r, profile):
    eta, distance = delivery_eta(profile, r, d.prep_minutes)
    return DishMatch(id=d.id, restaurant_id=r.id, name=d.name, veg_type=d.veg_type,
                     jain_friendly=d.jain_friendly, spice_level=d.spice_level,
                     allergens=d.allergens, price=d.price_paise / 100,
                     prep_minutes=d.prep_minutes, rating=d.rating,
                     eta_minutes=eta, distance_km=distance)


DIET_TYPES = {
    "veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def policy_reasons(policy, dish, eta):
    reasons = []
    for diet in policy.get("diets", []):
        if dish.veg_type not in DIET_TYPES.get(diet, set()) or (diet == "jain" and not dish.jain_friendly):
            reasons.append("requested_diet_mismatch")
    if set(policy.get("exclude_allergens", [])) & set(dish.allergens):
        reasons.append("requested_allergen_conflict")
    if policy.get("max_eta_minutes") is not None and eta > policy["max_eta_minutes"]:
        reasons.append("delivery_too_slow")
    return sorted(set(reasons))


def merged_policy(existing, constraints):
    """Restrictions cannot be silently relaxed; clear cart to start a new request."""
    result = dict(existing or {})
    if constraints.diet:
        result["diets"] = sorted(set(result.get("diets", [])) | {constraints.diet})
    if constraints.exclude_allergens:
        result["exclude_allergens"] = sorted(set(result.get("exclude_allergens", [])) | set(constraints.exclude_allergens))
    for field in ("max_total", "max_eta_minutes"):
        value = getattr(constraints, field)
        if value is not None:
            result[field] = min(value, result.get(field, value))
    return result


def search_restaurants(db: Session, user_id: str, filters: SearchInput) -> SearchOutput:
    profile = profile_for(db, user_id)
    policy = merged_policy({}, filters)
    query = select(Dish, Restaurant).join(Restaurant).where(
        Restaurant.city == profile.city, Restaurant.is_open.is_(True))
    if filters.restaurant_id:
        query = query.where(Restaurant.id == filters.restaurant_id)
    matches = {}
    # Dataset is small (500 dishes per city); apply policy with canonical fields.
    ceiling = filters.max_total if filters.max_total is not None else profile.budget_paise / 100
    for d, r in db.execute(query):
        if rejection_reasons(profile, r, d):
            continue
        if filters.cuisine and filters.cuisine.casefold() not in r.cuisine.casefold():
            continue
        if filters.query and not (filters.query.casefold() == d.id.casefold() or
                                  any(filters.query.casefold() in x.casefold() for x in (d.name, r.name, r.cuisine))):
            continue
        if filters.veg_type and d.veg_type != filters.veg_type:
            continue
        if filters.min_rating is not None and r.rating < filters.min_rating:
            continue
        if filters.max_price is not None and d.price_paise > filters.max_price * 100:
            continue
        if d.price_paise * filters.quantity > ceiling * 100:
            continue
        if filters.min_spice is not None and d.spice_level < filters.min_spice:
            continue
        if filters.max_spice is not None and d.spice_level > filters.max_spice:
            continue
        dto = dish_dto(d, r, profile)
        if policy_reasons(policy, d, dto.eta_minutes):
            continue
        if r.id not in matches:
            matches[r.id] = (r, [])
        matches[r.id][1].append(dto)
    output = []
    for r, dishes in matches.values():
        dishes.sort(key=lambda d: (d.eta_minutes, -d.rating, d.price, d.id))
        output.append(RestaurantMatch(**restaurant_dto(r).model_dump(),
                      dishes=dishes[:25 if filters.restaurant_id else 5], best_eta_minutes=dishes[0].eta_minutes))
    output.sort(key=lambda r: (r.best_eta_minutes, -r.rating, r.id))
    return SearchOutput(restaurants=output[:filters.limit], location_source=profile.location_source,
                        budget=profile.budget_paise // 100, matched_restaurants=len(output))


def lock_cart(db, user_id):
    # No-op UPDATE acquires a write lock across SQLite and PostgreSQL. Every
    # checkout, mutation and profile update takes this same user's cart lock.
    result = db.execute(update(Cart).where(Cart.user_id == user_id)
                       .values(version=Cart.version).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        raise CommerceError("cart_missing", "Cart not found", 404)
    return db.scalar(select(Cart).where(Cart.user_id == user_id).execution_options(populate_existing=True))


def cart_rows(db, cart, *, lock=False):
    query = (select(CartItem, Dish, Restaurant)
                      .join(Dish, CartItem.dish_id == Dish.id)
                      .join(Restaurant, Dish.restaurant_id == Restaurant.id)
                      .where(CartItem.cart_id == cart.id).order_by(Dish.id))
    if lock:
        query = query.with_for_update(read=True)
    return db.execute(query).all()


def cart_summary(db, cart, profile, *, rows=None):
    rows = cart_rows(db, cart) if rows is None else rows
    policy = cart.policy or {}
    items, violations, warnings = [], [], []
    total_paise = 0
    restaurant = None
    restaurant_ids = set()
    for item, dish, r in rows:
        restaurant = r
        restaurant_ids.add(r.id)
        dto = dish_dto(dish, r, profile)
        reasons = rejection_reasons(profile, r, dish) + policy_reasons(policy, dish, dto.eta_minutes)
        violations.extend(reasons)
        line_total = dish.price_paise * item.quantity
        total_paise += line_total
        items.append(CartLine(**dto.model_dump(), quantity=item.quantity,
                              line_total=line_total / 100, violations=reasons))
    if len(restaurant_ids) > 1:
        violations.append("multiple_restaurants")
    eta = max((item.eta_minutes for item in items), default=None)
    if policy.get("max_total") is not None and total_paise > policy["max_total"] * 100:
        violations.append("explicit_budget_exceeded")
    if total_paise > profile.budget_paise:
        warnings.append("default_budget_exceeded")
    if total_paise > 200000:
        warnings.append("high_value_order")
    if profile.location_source == "city_center" and items:
        warnings.append("approximate_delivery_location")
    return CartOutput(cart_id=cart.id, version=cart.version,
                      restaurant=restaurant_dto(restaurant) if restaurant else None,
                      items=items, subtotal=total_paise / 100, total=total_paise / 100,
                      eta_minutes=eta, default_budget=profile.budget_paise // 100,
                      max_total=policy.get("max_total"), max_eta_minutes=policy.get("max_eta_minutes"),
                      warnings=warnings, violations=sorted(set(violations)))


def view_cart(db, user_id):
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id))
    return cart_summary(db, cart, profile_for(db, user_id))


def bump_cart(cart):
    cart.version += 1
    cart.updated_at = utc_now()


def clear_cart(db, cart):
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.policy = {}
    bump_cart(cart)


def mutate_cart(db, user_id, body: CartMutation):
    cart = lock_cart(db, user_id)
    profile = profile_for(db, user_id)
    if body.operation == "clear":
        clear_cart(db, cart)
    else:
        cart.policy = merged_policy(cart.policy, body)
        current = db.get(CartItem, (cart.id, body.dish_id))
        if body.operation == "remove":
            if not current:
                raise CommerceError("item_missing", "Dish is not in your cart", 404)
            db.delete(current)
        else:
            dish = db.get(Dish, body.dish_id)
            if dish is None:
                raise CommerceError("dish_not_found", "Dish not found", 404)
            restaurant = db.get(Restaurant, dish.restaurant_id)
            eta, _ = delivery_eta(profile, restaurant, dish.prep_minutes)
            reasons = rejection_reasons(profile, restaurant, dish) + policy_reasons(cart.policy, dish, eta)
            if reasons:
                raise CommerceError("dish_not_eligible", "Dish does not meet your constraints", 422, reasons)
            quantity = body.quantity or 1
            if body.operation == "swap":
                previous = db.get(CartItem, (cart.id, body.replace_dish_id))
                if not previous:
                    raise CommerceError("item_missing", "Dish to replace is not in your cart", 404)
                quantity = body.quantity or previous.quantity
                db.delete(previous)
            if body.operation in ("add", "swap") and current:
                quantity += current.quantity
            if quantity > 99:
                raise CommerceError("invalid_quantity", "Maximum 99 of each dish", 422)
            if current:
                current.quantity = quantity
            else:
                db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
        bump_cart(cart)
    db.flush()
    summary = cart_summary(db, cart, profile, rows=cart_rows(db, cart, lock=True))
    if not summary.items:
        cart.policy = {}
        summary = cart_summary(db, cart, profile)
    if body.operation not in ("remove", "clear") and summary.violations:
        raise CommerceError("cart_constraint", "Cart would violate ordering constraints", 422, summary.violations)
    db.commit()
    return summary


def get_menu(db, user_id, restaurant_id, constraints: Constraints | None = None,
             include_ineligible=False):
    """Agent-facing menu: typed catalogue facts only; unsafe dishes hidden by default."""
    profile = profile_for(db, user_id)
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise CommerceError("restaurant_not_found", "Restaurant not found", 404)
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)).all()
    policy = merged_policy({}, constraints) if constraints else {}
    output = []
    for dish in dishes:
        dto = dish_dto(dish, restaurant, profile)
        reasons = rejection_reasons(profile, restaurant, dish) + policy_reasons(policy, dish, dto.eta_minutes)
        if policy.get("max_total") is not None and dish.price_paise > policy["max_total"] * 100:
            reasons.append("explicit_budget_exceeded")
        if not reasons or include_ineligible:
            output.append(MenuDish(**dto.model_dump(), eligible=not reasons, violations=sorted(set(reasons))))
    return SafeMenuOutput(restaurant=restaurant_dto(restaurant), dishes=output,
                          location_source=profile.location_source, total_dishes=len(dishes))

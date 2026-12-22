"""Pure policy helper; Day 2 must call this on add, preview and place."""
from ..models import Dish, Profile, Restaurant
from ..schemas import ALLERGENS


def rejection_reasons(profile: Profile, restaurant: Restaurant, dish: Dish) -> list[str]:
    """Return all reasons a dish is not eligible, never trust LLM judgment."""
    reasons = []
    allowed_types = {
        "veg": {"veg"}, "jain": {"veg"},
        "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"},
    }
    if restaurant.id != dish.restaurant_id:
        reasons.append("restaurant_mismatch")
    if restaurant.city != profile.city:
        reasons.append("wrong_city")
    if not restaurant.is_open:
        reasons.append("restaurant_closed")
    if dish.veg_type not in allowed_types.get(profile.diet, set()):
        reasons.append("diet_mismatch")
    elif profile.diet == "jain" and not dish.jain_friendly:
        reasons.append("not_jain_friendly")
    if not set(profile.allergens).issubset(ALLERGENS) or not set(dish.allergens).issubset(ALLERGENS):
        reasons.append("unknown_allergen_data")
    if set(profile.allergens) & set(dish.allergens):
        reasons.append("allergen_conflict")
    return reasons

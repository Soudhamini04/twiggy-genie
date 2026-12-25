"""Small deterministic request parser: also the explicit no-key demo planner."""
import re

ALLERGEN_PATTERNS = {
    "peanut": r"peanuts?", "dairy": r"dairy|milk", "gluten": r"gluten|wheat",
    "soy": r"soy|soya", "tree_nut": r"tree[ _-]?nuts?", "egg": r"eggs?",
    "shellfish": r"shellfish|prawns?|shrimp",
}
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "ek": 1, "do": 2, "teen": 3}
NAMED_DISHES = ("mysore masala dosa", "paneer biryani", "chicken biryani", "prawn curry", "egg fried rice",
                "butter chicken", "masala dosa", "paneer tikka", "dal makhani", "fried rice", "idli")
YES = re.compile(r"^(yes|yes please|yes order it|yes place (?:the )?order|confirm|confirm order|place (?:the )?order|haan|ha|han|haan karo|go ahead|proceed|sure)[.! ]*$", re.I)
NO = re.compile(r"^(no|no thanks|no thank you|not now|don't order|do not order|cancel|cancel it|nahi|nahin)[.! ]*$", re.I)


def clean(text):
    return " ".join(re.sub(r"(?<!\d),|,(?!\d)|!", " ", text.casefold()).split())


def affirmative(text):
    return bool(YES.fullmatch(clean(text)))


def negative(text):
    return bool(NO.fullmatch(clean(text)))


def constraints(text):
    t = clean(text)
    result = {}
    price = re.search(r"(?:under|below|within|budget(?: of)?|less than|up to|upto|max(?:imum)?|<=|se kam)\s*(?:₹|rs\.?\s*|inr\s*)?([\d,]+)(?!\d)(?!\s*(?:min|minutes))", t)
    # 'within 30 minutes' is ETA, not a rupee cap.
    if price and re.match(r"\s*(?:min|minutes|mins)", t[price.end():]):
        price = None
    if price:
        amount = int(price.group(1).replace(",", ""))
        if 0 < amount <= 100000:
            result["max_total"] = amount
    eta = re.search(r"(\d+)\s*(?:minutes?|mins?)\b", t)
    if eta and 0 < int(eta.group(1)) <= 180:
        result["max_eta_minutes"] = int(eta.group(1))
    if re.search(r"\bjain\b", t):
        result["diet"] = "jain"
    elif re.search(r"\b(?:eggetarian)\b", t):
        result["diet"] = "eggetarian"
    elif re.search(r"\b(?:vegetarian|veg)\b", t) and not re.search(r"non[- ]?veg", t):
        result["diet"] = "veg"
    exclude = []
    for label, pattern in ALLERGEN_PATTERNS.items():
        if re.search(r"(?:no|without|avoid|allergic to|allergy to|allergic)\s+(?:any\s+)?(?:"+pattern+r")\b", t) or re.search(r"\b(?:"+pattern+r")[ -]free\b",t):
            exclude.append(label)
    if exclude:
        result["exclude_allergens"] = sorted(set(exclude))
    return result


def merge_constraints(old, new):
    result = dict(old)
    if new.get("diet"):
        # Prefer stricter diet; backend also independently enforces profile diet.
        rank = {"nonveg":0,"eggetarian":1,"veg":2,"jain":3}
        result["diet"] = max([new["diet"], result.get("diet", "nonveg")],key=rank.get)
    if new.get("exclude_allergens"):
        result["exclude_allergens"] = sorted(set(result.get("exclude_allergens", [])) | set(new["exclude_allergens"]))
    for key in ("max_total", "max_eta_minutes"):
        if new.get(key) is not None:
            result[key] = min(result.get(key, new[key]), new[key])
    return result


def quantity(text, default=1):
    t=clean(text)
    match=re.search(r"\b(?:make it|make that|for|quantity(?: to)?|set (?:it )?to|order|get me|add)\s+(\d+|"+ "|".join(WORDS) +r")\b",t)
    if not match:
        return default
    value=match.group(1)
    number=int(value) if value.isdigit() else WORDS[value]
    return min(99,max(1,number))


def parse_search(text):
    t=clean(text)
    params = {}
    if "less spicy" in t or "mild" in t or "light " in t:
        params["max_spice"] = 2
    elif "spicy" in t or "teekha" in t:
        params["min_spice"] = 3
    # Specific dishes must never be substituted silently for a named dish.
    for phrase in (*NAMED_DISHES, "biryani", "paneer", "dosa"):
        if phrase in t:
            params["query"] = phrase
            break
    if not params.get("query"):
        for phrase, cuisine in (("south indian","South Indian"),("north indian","North Indian"),
                                ("chinese","Chinese"),("dessert","Desserts"),("street food","Street Food"),
                                ("healthy","Healthy"),("seafood","Seafood")):
            if phrase in t:
                params["cuisine"] = cuisine
                break
    restaurant_match=re.search(r"\bfrom (.+?)(?:\s*,|\s+whatever|\s+under|\s+within|$)", t)
    if restaurant_match:
        params["query"] = restaurant_match.group(1).strip()
    dish_id = re.search(r"\bd\d{4}\b", t)
    if dish_id:
        params["dish_id"] = dish_id.group(0).upper()
    params["quantity"] = quantity(t)
    return params


def exact_order_target(text):
    """Recognize simple, positive single-item orders with an explicit target.

    This is deliberately narrow: suggestions, alternatives and complicated
    sentences continue to the normal planner. IDs refer to actual catalogue IDs.
    """
    t = clean(text).rstrip(".! ")
    if re.search(r"\b(?:or|and|not|instead|except|avoid|without|don't|no)\b", t):
        return None
    command = re.match(r"^(?:please\s+)?(?:order|get me|add|i want|i'd like)\s+", t)
    body = t[command.end():] if command else t
    restaurant = None
    if " from " in " " + body and command:
        source = re.fullmatch(r"(.*?)\bfrom\s+([\w '&.-]+?)(?:\s+whatever (?:they|you) recommend)?", body)
        if source:
            body, restaurant = source[1].strip(), source[2].strip()
            if re.match(r"^(?:any|a|an|nearby|some|the)\b", restaurant):
                return None
        else:
            return None
    if not body and restaurant:
        return {"restaurant": restaurant, "quantity": 1}
    qty = r"(?:\d+|" + "|".join(WORDS) + r")"
    body = re.sub(r"^(?:" + qty + r"|a|an)\s+", "", body)
    # Only accept simple trailing serving/purpose phrases, not free-form edits.
    body = re.sub(r"\s+for\s+(?:" + qty + r"|(?:the|my|our)\s+(?:office|team|family|friends|group))$", "", body)
    body = re.sub(r"\s+please$", "", body).strip()
    match = re.fullmatch(r"(?:(?P<name>[^()]+?)\s+)?\(?(?P<id>d\d{4})\)?", body)
    if match and command:
        return {"dish_id": match["id"].upper(), "dish_name": (match["name"] or "").strip() or None,
                "restaurant": restaurant, "quantity": quantity(t)}
    for name in NAMED_DISHES:
        if body in {name, name + "s"}:
            return {"dish_name": name, "restaurant": restaurant, "quantity": quantity(t)}
    return None


def is_ambiguous(text):
    t=clean(text)
    if t in {"something nice","something good","food","hungry","i am hungry","order food","something","hi","hello","hey","suggest something"}:
        return True
    if t in {"cart","view cart","add it","add that","order it","get that","get it","yes add it"} or parse_search(t).get("dish_id"):
        return False
    if len(t.split()) <= 2 and not parse_search(t).get("query") and not parse_search(t).get("cuisine") and not constraints(t):
        return True
    return False


# Conservative shortcuts for plainly requested, explicitly named ingredients.
# These are UX refusals, not a substitute for canonical catalogue validation.
NAMED_ALLERGEN_DISHES = (
    (r"(?:prawn|shrimp)\s+(?:curry|masala|fry|biryani)", "shellfish"),
    (r"crab\s+(?:curry|masala|fry)", "shellfish"),
    (r"lobster\s+(?:curry|masala)", "shellfish"),
    (r"egg\s+(?:fried rice|curry|biryani|omelette)", "egg"),
    (r"peanut\s+(?:chikki|chutney|salad)", "peanut"),
    (r"(?:paneer\s+(?:biryani|tikka|curry|masala)|kadai\s+paneer|butter\s+chicken)", "dairy"),
)
NAMED_MEAT_DISHES = (
    r"(?:chicken|mutton|prawn|shrimp|crab|fish)\s+(?:biryani|curry|masala|fry|tikka|rice)",
    r"butter\s+chicken", r"rogan\s+josh",
)
NAMED_EGG_DISHES = (r"egg\s+(?:fried rice|curry|biryani|omelette)",)


def requested_match(text, pattern):
    """Ignore a dish mentioned as something to avoid, not something to add."""
    for match in re.finditer(r"\b(?:"+pattern+r")\b", text):
        prefix = text[:match.start()]
        suffix = text[match.end():]
        if re.search(r"\b(?:no|not|without|avoid|excluding|allergic to|allergy to|don't want|do not want|instead of|free of)\s+(?:any\s+|the\s+)?$",prefix):
            continue
        if re.match(r"\s*[- ]?free\b",suffix):
            continue
        return match.group(0)
    return None


def direct_food_conflict(message, profile, restrictions):
    """Explain obvious contradictions consistently in both demo and LLM mode.

    We only detect explicitly named ingredient/dish combinations. The backend
    still validates structured allergen labels, diet, city, etc. for every dish.
    """
    text = clean(message)
    allergens = set(profile.get("allergens", [])) | set(restrictions.get("exclude_allergens", []))
    for pattern, allergen in NAMED_ALLERGEN_DISHES:
        requested = requested_match(text, pattern)
        if requested and allergen in allergens:
            return (f"I can't add {requested} because it conflicts with your {allergen.replace('_',' ')} restriction. "
                    f"Would you like me to look for a compatible alternative instead?")
    rank = {"nonveg":0, "eggetarian":1, "veg":2, "jain":3}
    diet = max((profile.get("diet","nonveg"), restrictions.get("diet","nonveg")),key=rank.get)
    patterns = list(NAMED_MEAT_DISHES) if diet != "nonveg" else []
    if diet in {"veg","jain"}:
        patterns += list(NAMED_EGG_DISHES)
    for pattern in patterns:
        requested = requested_match(text,pattern)
        if requested:
            return (f"I can't add {requested} because it conflicts with your {diet} diet. "
                    "Would you like me to look for a compatible alternative instead?")
    return None

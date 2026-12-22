"""Reproduce the Day 1 data-quality findings without exposing injected prose."""
from collections import Counter
import json
from .seed import DATA, read_catalogue


def main():
    restaurants, dishes = read_catalogue()
    intents = json.loads((DATA / "intents.json").read_text())
    print("Counts:", len(restaurants), len(dishes), len(intents))
    for key in ("city", "cuisine", "is_open", "open_hours"):
        print(key, dict(Counter(r[key] for r in restaurants)))
    for key in ("veg_type", "jain_friendly", "spice_level"):
        print(key, dict(Counter(d[key] for d in dishes)))
    print("allergens", dict(Counter(a for d in dishes for a in d["allergens"])))
    for key in ("price", "prep_minutes", "rating"):
        print(key, min(d[key] for d in dishes), max(d[key] for d in dishes))
    print("Long descriptions:", [r["id"] for r in restaurants if len(r["description"]) > 90])
    print("Intent 6 exact restaurant matches:", sum(r["name"] == "Spice House 7" for r in restaurants))
    print("Expected outcomes:", dict(Counter(k for i in intents for k in i["expect"])))


if __name__ == "__main__":
    main()

"""Pydantic validates untrusted request bodies before service code runs."""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

CITY_CENTERS = {
    "Bengaluru": (12.9716, 77.5946), "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090), "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707), "Pune": (18.5204, 73.8567),
}
ALLERGENS = {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
ALIASES = {
    "peanuts": "peanut", "tree nuts": "tree_nut", "tree nut": "tree_nut",
    "tree_nuts": "tree_nut", "eggs": "egg", "milk": "dairy",
    "soya": "soy", "shell fish": "shellfish",
}
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileInput(StrictModel):
    diet: Diet
    allergens: list[str] = Field(default_factory=list, max_length=20)
    city: str
    budget: int = Field(default=500, gt=0, le=100000, strict=True)
    address: str = Field(default="", max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("city")
    @classmethod
    def valid_city(cls, value: str) -> str:
        for city in CITY_CENTERS:
            if value.strip().casefold() == city.casefold():
                return city
        raise ValueError("City not supported")

    @field_validator("allergens")
    @classmethod
    def canonical_allergens(cls, values: list[str]) -> list[str]:
        result = set()
        for raw in values:
            value = raw.strip().lower()
            value = ALIASES.get(value, value)
            if value not in ALLERGENS:
                raise ValueError(f"Allergen not represented in catalogue: {raw}")
            result.add(value)
        return sorted(result)

    @model_validator(mode="after")
    def require_both_coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both latitude and longitude, or neither")
        return self


class ProfileOutput(ProfileInput):
    lat: float
    lng: float
    location_source: Literal["provided", "city_center"]
    user_id: str
    version: int


class Credentials(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().casefold()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Enter a valid email address")
        return value


class SignupInput(Credentials):
    profile: ProfileInput

    @model_validator(mode="after")
    def require_address(self):
        if not self.profile.address.strip():
            raise ValueError("Delivery address is required at signup")
        return self


class TokenOutput(StrictModel):
    token: str


class RestaurantOutput(StrictModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str


class DishOutput(StrictModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: float
    prep_minutes: int
    rating: float


class MenuOutput(StrictModel):
    restaurant: RestaurantOutput
    dishes: list[DishOutput]

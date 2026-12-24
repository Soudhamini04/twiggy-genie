"""Input/output contracts shared by REST and, on Day 3, MCP."""
from datetime import datetime
from typing import Literal
from pydantic import Field, field_validator, model_validator
from .schemas import StrictModel, Diet, ProfileInput, DishOutput, RestaurantOutput, ProfileOutput


class Constraints(StrictModel):
    diet: Diet | None = None
    exclude_allergens: list[str] = Field(default_factory=list, max_length=20)
    max_total: int | None = Field(default=None, gt=0, le=100000, strict=True)
    max_eta_minutes: int | None = Field(default=None, gt=0, le=180, strict=True)

    @field_validator("exclude_allergens")
    @classmethod
    def allergens(cls, values):
        return ProfileInput.canonical_allergens(values)


class SearchInput(Constraints):
    query: str | None = Field(default=None, max_length=150)
    cuisine: str | None = Field(default=None, max_length=60)
    restaurant_id: str | None = Field(default=None, max_length=4)
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    max_price: int | None = Field(default=None, gt=0, le=100000, strict=True)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    min_spice: int | None = Field(default=None, ge=0, le=5, strict=True)
    max_spice: int | None = Field(default=None, ge=0, le=5, strict=True)
    quantity: int = Field(default=1, ge=1, le=99, strict=True)
    limit: int = Field(default=10, ge=1, le=20, strict=True)

    @model_validator(mode="after")
    def spice_range(self):
        if self.min_spice is not None and self.max_spice is not None and self.min_spice > self.max_spice:
            raise ValueError("min_spice must not exceed max_spice")
        return self


class DishMatch(DishOutput):
    eta_minutes: int
    distance_km: float


class RestaurantMatch(RestaurantOutput):
    best_eta_minutes: int
    dishes: list[DishMatch]


class SearchOutput(StrictModel):
    restaurants: list[RestaurantMatch]
    location_source: Literal["provided", "city_center"]
    budget: int
    matched_restaurants: int


class CartMutation(Constraints):
    operation: Literal["add", "set", "remove", "clear", "swap"] = "add"
    dish_id: str | None = Field(default=None, max_length=5)
    replace_dish_id: str | None = Field(default=None, max_length=5)
    quantity: int | None = Field(default=None, ge=1, le=99, strict=True)

    @model_validator(mode="after")
    def validate_operation(self):
        if self.operation != "clear" and not self.dish_id:
            raise ValueError("dish_id required")
        if self.operation == "swap" and (not self.replace_dish_id or self.replace_dish_id == self.dish_id):
            raise ValueError("swap needs a different replace_dish_id")
        return self


class CartLine(DishMatch):
    quantity: int
    line_total: float
    violations: list[str]


class CartOutput(StrictModel):
    cart_id: str
    version: int
    restaurant: RestaurantOutput | None
    items: list[CartLine]
    subtotal: float
    total: float
    eta_minutes: int | None
    default_budget: int
    max_total: int | None
    max_eta_minutes: int | None
    warnings: list[str]
    violations: list[str]


class PreviewOutput(StrictModel):
    cart: CartOutput
    confirmation_id: str
    expires_at: datetime
    requires_reconfirmation: bool
    message: str


class PlaceInput(StrictModel):
    confirmation_id: str = Field(min_length=20, max_length=200)


class OrderLine(StrictModel):
    dish_id: str
    name: str
    price: float
    quantity: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]


class EventOutput(StrictModel):
    status: str
    created_at: datetime


class OrderOutput(StrictModel):
    order_id: str
    restaurant_id: str
    status: str
    total: float
    eta_minutes: int
    placed_at: datetime
    items: list[OrderLine]
    events: list[EventOutput]


class PlaceOutput(StrictModel):
    status: Literal["placed", "confirmation_required"]
    order: OrderOutput | None = None
    preview: PreviewOutput | None = None


class ProfileUpdateOutput(ProfileOutput):
    cart_cleared: bool


class MenuDish(DishMatch):
    eligible: bool
    violations: list[str]


class SafeMenuOutput(StrictModel):
    restaurant: RestaurantOutput
    dishes: list[MenuDish]
    location_source: Literal["provided", "city_center"]
    total_dishes: int

from pydantic import BaseModel, Field

from app.db.enums import CartStatus, VegType


class CartAddItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1)


class CartUpdateItemRequest(BaseModel):
    quantity: int = Field(ge=0)


class CartItemOut(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    veg_type: VegType
    jain_friendly: bool
    allergens: list[str]
    quantity: int
    unit_price: int
    line_total: int


class CartOut(BaseModel):
    id: str
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    status: CartStatus
    items: list[CartItemOut]
    subtotal: int
    delivery_fee: int
    total_amount: int
    estimated_eta_minutes: int | None = None
    within_user_budget: bool = True
    user_budget: int = 500
    budget_warning: str | None = None

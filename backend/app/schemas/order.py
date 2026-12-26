from datetime import datetime

from pydantic import BaseModel, Field

from app.db.enums import OrderStatus
from app.schemas.cart import CartItemOut


class OrderPreviewRequest(BaseModel):
    delivery_address: str | None = Field(default=None, max_length=500)
    high_value_confirmed: bool = False


class OrderPreviewOut(BaseModel):
    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    items: list[CartItemOut]
    subtotal: int
    delivery_fee: int
    total_amount: int
    estimated_eta_minutes: int
    requires_high_value_reconfirm: bool
    high_value_confirmed: bool
    within_user_budget: bool
    user_budget: int
    budget_warning: str | None = None


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=64)
    delivery_address: str | None = Field(default=None, max_length=500)
    high_value_confirmed: bool = False


class OrderItemOut(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    quantity: int
    unit_price: int
    line_total: int


class OrderOut(BaseModel):
    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str | None = None
    status: OrderStatus
    delivery_address: str
    subtotal: int
    delivery_fee: int
    total_amount: int
    estimated_eta_minutes: int
    confirmation_id: str
    placed_at: datetime
    status_updated_at: datetime
    cancelled_at: datetime | None = None
    items: list[OrderItemOut]


class OrderListResponse(BaseModel):
    items: list[OrderOut]
    total: int

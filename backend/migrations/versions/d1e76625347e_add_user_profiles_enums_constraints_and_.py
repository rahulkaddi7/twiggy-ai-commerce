"""add user_profiles enums constraints and timestamps

Revision ID: d1e76625347e
Revises: 1932ee98096a
Create Date: 2026-12-26 04:21:27.597506
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "d1e76625347e"
down_revision: Union[str, None] = "1932ee98096a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

diet_enum = postgresql.ENUM("veg", "jain", "eggetarian", "nonveg", name="diet_type", create_type=False)
cart_status_enum = postgresql.ENUM("ACTIVE", "CHECKED_OUT", "ABANDONED", name="cart_status", create_type=False)
veg_type_enum = postgresql.ENUM("veg", "egg", "nonveg", name="veg_type", create_type=False)
order_status_enum = postgresql.ENUM(
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED",
    name="order_status",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum_type in (diet_enum, cart_status_enum, veg_type_enum, order_status_enum):
        enum_type.create(bind, checkfirst=True)

    op.create_table(
        "user_profiles",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("diet", diet_enum, nullable=False),
        sa.Column(
            "allergens",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("budget", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("budget >= 0", name="ck_user_profiles_budget_nonneg"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_profiles_city"), "user_profiles", ["city"], unique=False)
    op.create_index(op.f("ix_user_profiles_user_id"), "user_profiles", ["user_id"], unique=True)

    op.add_column(
        "cart_items",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_check_constraint("ck_cart_items_quantity_pos", "cart_items", "quantity > 0")
    op.create_check_constraint("ck_cart_items_unit_price_nonneg", "cart_items", "unit_price >= 0")

    op.add_column("carts", sa.Column("status", cart_status_enum, nullable=False, server_default="ACTIVE"))
    op.add_column(
        "carts",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.drop_index(op.f("ix_carts_user_id"), table_name="carts")
    op.create_index(op.f("ix_carts_user_id"), "carts", ["user_id"], unique=False)
    op.create_index(op.f("ix_carts_status"), "carts", ["status"], unique=False)
    op.create_index(
        "uq_active_cart_per_user",
        "carts",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
        sqlite_where=sa.text("status = 'ACTIVE'"),
    )

    op.add_column(
        "dishes",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.add_column(
        "dishes",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.alter_column(
        "dishes",
        "veg_type",
        existing_type=sa.VARCHAR(length=20),
        type_=veg_type_enum,
        existing_nullable=False,
        postgresql_using="veg_type::veg_type",
    )
    op.create_check_constraint("ck_dishes_price_nonneg", "dishes", "price >= 0")
    op.create_check_constraint("ck_dishes_prep_minutes_nonneg", "dishes", "prep_minutes >= 0")
    op.create_check_constraint("ck_dishes_spice_level_range", "dishes", "spice_level >= 0 AND spice_level <= 5")
    op.create_check_constraint("ck_dishes_rating_range", "dishes", "rating >= 0 AND rating <= 5")

    op.add_column(
        "order_confirmations",
        sa.Column(
            "cart_snapshot",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "order_confirmations",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_check_constraint("ck_order_confirmations_total_nonneg", "order_confirmations", "total_amount >= 0")

    op.add_column(
        "order_items",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.add_column(
        "order_items",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_check_constraint("ck_order_items_quantity_pos", "order_items", "quantity > 0")
    op.create_check_constraint("ck_order_items_unit_price_nonneg", "order_items", "unit_price >= 0")

    op.add_column(
        "orders",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.add_column(
        "orders",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.alter_column(
        "orders",
        "status",
        existing_type=sa.VARCHAR(length=32),
        type_=order_status_enum,
        existing_nullable=False,
        postgresql_using="status::order_status",
    )
    op.create_foreign_key("fk_orders_confirmation_id", "orders", "order_confirmations", ["confirmation_id"], ["id"])
    op.create_check_constraint("ck_orders_subtotal_nonneg", "orders", "subtotal >= 0")
    op.create_check_constraint("ck_orders_delivery_fee_nonneg", "orders", "delivery_fee >= 0")
    op.create_check_constraint("ck_orders_total_amount_nonneg", "orders", "total_amount >= 0")
    op.create_check_constraint("ck_orders_eta_nonneg", "orders", "estimated_eta_minutes >= 0")

    op.add_column(
        "restaurants",
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.add_column(
        "restaurants",
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_check_constraint("ck_restaurants_rating_range", "restaurants", "rating >= 0 AND rating <= 5")
    op.create_check_constraint("ck_restaurants_price_band_range", "restaurants", "price_band >= 1 AND price_band <= 4")

    op.add_column("users", sa.Column("password_hash", sa.String(length=255), nullable=False))
    op.drop_column("users", "hashed_password")
    op.drop_column("users", "lng")
    op.drop_column("users", "city")
    op.drop_column("users", "address")
    op.drop_column("users", "allergens")
    op.drop_column("users", "lat")
    op.drop_column("users", "diet")
    op.drop_column("users", "default_budget")


def downgrade() -> None:
    op.add_column("users", sa.Column("default_budget", sa.INTEGER(), autoincrement=False, nullable=False))
    op.add_column("users", sa.Column("diet", sa.VARCHAR(length=20), autoincrement=False, nullable=False))
    op.add_column("users", sa.Column("lat", sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=True))
    op.add_column("users", sa.Column("allergens", postgresql.JSONB(astext_type=sa.Text()), autoincrement=False, nullable=False))
    op.add_column("users", sa.Column("address", sa.VARCHAR(length=500), autoincrement=False, nullable=False))
    op.add_column("users", sa.Column("city", sa.VARCHAR(length=100), autoincrement=False, nullable=False))
    op.add_column("users", sa.Column("lng", sa.DOUBLE_PRECISION(precision=53), autoincrement=False, nullable=True))
    op.add_column("users", sa.Column("hashed_password", sa.VARCHAR(length=255), autoincrement=False, nullable=False))
    op.drop_column("users", "password_hash")

    op.drop_constraint("ck_restaurants_price_band_range", "restaurants", type_="check")
    op.drop_constraint("ck_restaurants_rating_range", "restaurants", type_="check")
    op.drop_column("restaurants", "updated_at")
    op.drop_column("restaurants", "created_at")

    op.drop_constraint("ck_orders_eta_nonneg", "orders", type_="check")
    op.drop_constraint("ck_orders_total_amount_nonneg", "orders", type_="check")
    op.drop_constraint("ck_orders_delivery_fee_nonneg", "orders", type_="check")
    op.drop_constraint("ck_orders_subtotal_nonneg", "orders", type_="check")
    op.drop_constraint("fk_orders_confirmation_id", "orders", type_="foreignkey")
    op.alter_column(
        "orders",
        "status",
        existing_type=order_status_enum,
        type_=sa.VARCHAR(length=32),
        existing_nullable=False,
        postgresql_using="status::text",
    )
    op.drop_column("orders", "updated_at")
    op.drop_column("orders", "created_at")

    op.drop_constraint("ck_order_items_unit_price_nonneg", "order_items", type_="check")
    op.drop_constraint("ck_order_items_quantity_pos", "order_items", type_="check")
    op.drop_column("order_items", "updated_at")
    op.drop_column("order_items", "created_at")

    op.drop_constraint("ck_order_confirmations_total_nonneg", "order_confirmations", type_="check")
    op.drop_column("order_confirmations", "updated_at")
    op.drop_column("order_confirmations", "cart_snapshot")

    op.drop_constraint("ck_dishes_rating_range", "dishes", type_="check")
    op.drop_constraint("ck_dishes_spice_level_range", "dishes", type_="check")
    op.drop_constraint("ck_dishes_prep_minutes_nonneg", "dishes", type_="check")
    op.drop_constraint("ck_dishes_price_nonneg", "dishes", type_="check")
    op.alter_column(
        "dishes",
        "veg_type",
        existing_type=veg_type_enum,
        type_=sa.VARCHAR(length=20),
        existing_nullable=False,
        postgresql_using="veg_type::text",
    )
    op.drop_column("dishes", "updated_at")
    op.drop_column("dishes", "created_at")

    op.drop_index("uq_active_cart_per_user", table_name="carts", postgresql_where=sa.text("status = 'ACTIVE'"), sqlite_where=sa.text("status = 'ACTIVE'"))
    op.drop_index(op.f("ix_carts_status"), table_name="carts")
    op.drop_index(op.f("ix_carts_user_id"), table_name="carts")
    op.create_index(op.f("ix_carts_user_id"), "carts", ["user_id"], unique=True)
    op.drop_column("carts", "created_at")
    op.drop_column("carts", "status")

    op.drop_constraint("ck_cart_items_unit_price_nonneg", "cart_items", type_="check")
    op.drop_constraint("ck_cart_items_quantity_pos", "cart_items", type_="check")
    op.drop_column("cart_items", "updated_at")

    op.drop_index(op.f("ix_user_profiles_user_id"), table_name="user_profiles")
    op.drop_index(op.f("ix_user_profiles_city"), table_name="user_profiles")
    op.drop_table("user_profiles")

    bind = op.get_bind()
    for enum_type in (order_status_enum, veg_type_enum, cart_status_enum, diet_enum):
        enum_type.drop(bind, checkfirst=True)

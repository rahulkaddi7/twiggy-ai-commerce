from fastapi import APIRouter

from app.api import auth, carts, chat, eval, menus, orders, restaurants, users

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(eval.router)
api_router.include_router(restaurants.router)
api_router.include_router(menus.router)
api_router.include_router(carts.router)
api_router.include_router(orders.router)
api_router.include_router(chat.router)

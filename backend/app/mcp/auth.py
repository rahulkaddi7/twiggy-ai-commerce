"""Bearer token authentication and per-user DB session helper for MCP tools."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.mcpserver.context import Context
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, TwiggyError
from app.core.security import decode_access_token
from app.db import session as db_session
from app.db.models import User
from app.dependencies import resolve_user_from_token

T = TypeVar("T")


def _verify_jwt_and_user_sync(token: str) -> AccessToken | None:
    """Validate JWT signature/expiry and confirm the user record exists."""
    try:
        payload = decode_access_token(token)
    except AuthenticationError:
        return None

    user_id = str(payload["sub"])
    with db_session.SessionLocal() as db:
        exists = db.scalar(select(User.id).where(User.id == user_id))
        if exists is None:
            return None

    exp = payload.get("exp")
    return AccessToken(
        token=token,
        client_id=user_id,
        subject=user_id,
        scopes=["mcp"],
        expires_at=int(exp) if exp is not None else None,
    )


class TwiggyTokenVerifier(TokenVerifier):
    """MCP TokenVerifier backing /mcp Streamable HTTP bearer authentication."""

    async def verify_token(self, token: str) -> AccessToken | None:
        return await anyio.to_thread.run_sync(_verify_jwt_and_user_sync, token)


def extract_bearer_token(ctx: Context | None) -> str:
    """Extract verified bearer token from MCP auth context or request headers."""
    access_token = get_access_token()
    if access_token is not None and access_token.token:
        return access_token.token

    if ctx is not None:
        headers = getattr(ctx, "headers", None)
        if headers:
            for key, value in headers.items():
                if str(key).lower() == "authorization" and str(value).lower().startswith("bearer "):
                    return str(value)[7:].strip()

    raise ToolError("[AUTHENTICATION_ERROR] Missing or invalid bearer token.")


async def run_user_tool(ctx: Context | None, fn: Callable[[Session, User], T]) -> T:
    """Run a synchronous service operation scoped to the authenticated MCP user."""
    token = extract_bearer_token(ctx)

    def _execute() -> T:
        with db_session.SessionLocal() as db:
            user = resolve_user_from_token(token, db)
            return fn(db, user)

    try:
        return await anyio.to_thread.run_sync(_execute)
    except TwiggyError as exc:
        raise ToolError(f"[{exc.code}] {exc.detail}") from exc

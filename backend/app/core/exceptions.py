from typing import Any


class TwiggyError(Exception):
    """Base application error translated cleanly by FastAPI and MCP handlers."""

    status_code: int = 400
    code: str = "TWIGGY_ERROR"

    def __init__(
        self,
        detail: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.extra = extra or {}


class AuthenticationError(TwiggyError):
    status_code = 401
    code = "AUTHENTICATION_ERROR"


class ForbiddenError(TwiggyError):
    status_code = 403
    code = "FORBIDDEN"


class NotFoundError(TwiggyError):
    status_code = 404
    code = "NOT_FOUND"


class ConflictError(TwiggyError):
    status_code = 409
    code = "CONFLICT"


class ValidationError(TwiggyError):
    status_code = 422
    code = "VALIDATION_ERROR"


class GuardrailViolationError(TwiggyError):
    status_code = 422
    code = "GUARDRAIL_VIOLATION"


class ConfirmationRequiredError(TwiggyError):
    status_code = 409
    code = "CONFIRMATION_REQUIRED"


class RateLimitError(TwiggyError):
    status_code = 429
    code = "RATE_LIMITED"

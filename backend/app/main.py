from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.config import settings
from app.core.exceptions import TwiggyError
from app.mcp.server import mcp_http_app, mcp_server
from app.simulator.order_simulator import OrderSimulator

order_simulator = OrderSimulator()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage MCP Streamable HTTP session manager and background order simulator."""
    mcp_http_app.prepare_session_manager()
    async with mcp_server.session_manager.run():
        if settings.ENVIRONMENT != "test":
            order_simulator.start()
        try:
            yield
        finally:
            await order_simulator.stop()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(TwiggyError)
async def handle_twiggy_error(_request: Request, exc: TwiggyError) -> JSONResponse:
    """Translate domain and guardrail exceptions into structured JSON responses."""
    content: dict[str, object] = {"detail": exc.detail, "code": exc.code}
    if exc.extra:
        content["extra"] = exc.extra
    return JSONResponse(status_code=exc.status_code, content=content)


app.include_router(api_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness endpoint for deployment health checks."""
    return {"status": "ok"}


# Mount Streamable HTTP MCP endpoint at /mcp after REST routes
app.mount("/", mcp_http_app)

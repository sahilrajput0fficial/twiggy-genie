from contextlib import asynccontextmanager
import importlib.util
import logging
import time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from fastapi.middleware.cors import CORSMiddleware
from fastapi import APIRouter, FastAPI, Request
from mcp.server.transport_security import TransportSecuritySettings
from sqlmodel import SQLModel

from .agent.genie import checkpointer_lifespan
from .core import tables  
from .core.config import settings
from .core.db import engine, to_psycopg_url
from .core.errors import register_exception_handlers
from .core.logging import configure_logging, request_id_ctx
from .core.metrics import (
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS_TOTAL,
    metrics_response,
)
from .mcp_server.server import mcp
from .routes.auth import router as auth_router
from .routes.cart import router as cart_router
from .routes.chat import router as chat_router
from .routes.eval import router as eval_router
from .routes.memory import router as memory_router
from .routes.orders import router as orders_router
from .routes.restaurants import (
    router as restaurants_router,
    search_router,
)
from .services.memory import store_lifespan

SEED_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "seed_db.py"

_mcp_parts = urlsplit(settings.mcp_server_url)
_allowed_mcp_hosts = [
    h
    for h in dict.fromkeys(
        [
            "127.0.0.1:*",
            "localhost:*",
            "[::1]:*",
            _mcp_parts.netloc,
            f"{_mcp_parts.hostname}:*" if _mcp_parts.hostname else "",
        ]
    )
    if h
]

mcp_app = mcp.streamable_http_app(
    streamable_http_path="/",
    json_response=True,
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=_allowed_mcp_hosts,
        allowed_origins=settings.allowed_origins,
    ),
)


def _load_seed_module():
    spec = importlib.util.spec_from_file_location("seed_db", SEED_SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load seed script from {SEED_SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def init_db_and_seed() -> None:
    # Schema changes are managed via Alembic (`alembic upgrade head`).
    # Keep create_all only as a zero-friction fallback in local dev.
    if settings.environment == "dev":
        SQLModel.metadata.create_all(engine)

    if settings.seed_on_startup:
        seed_module = _load_seed_module()
        raw_url = seed_module.resolve_database_url(settings.database_url or None)
        seed_module.seed(to_psycopg_url(raw_url), reset=False)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db_and_seed()
    async with checkpointer_lifespan():
        async with store_lifespan():
            async with mcp.session_manager.run():
                yield

configure_logging()
http_logger = logging.getLogger("twiggy.http")

app = FastAPI(lifespan=lifespan)
register_exception_handlers(app)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid4().hex[:12]
    token = request_id_ctx.set(req_id)
    start = time.perf_counter()
    try:
        response = await call_next(request)
        duration_s = time.perf_counter() - start
        duration_ms = round(duration_s * 1000, 2)
        response.headers["X-Request-ID"] = req_id

        # Use the matched route template (e.g. /api/orders/{order_id}) to keep
        # Prometheus label cardinality bounded instead of raw IDs.
        route = request.scope.get("route")
        path_label = route.path if route is not None else "unmatched"
        if path_label not in ("/metrics", "/api/metrics"):
            HTTP_REQUESTS_TOTAL.labels(
                request.method,
                path_label,
                str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION.labels(request.method, path_label).observe(duration_s)

        http_logger.info(
            "http_request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
    finally:
        request_id_ctx.reset(token)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=(
        r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
        if settings.environment == "dev"
        else None
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


api_router = APIRouter(prefix="/api")
api_router.include_router(auth_router)
api_router.include_router(eval_router)
api_router.include_router(restaurants_router)
api_router.include_router(search_router)
api_router.include_router(cart_router)
api_router.include_router(orders_router)
api_router.include_router(chat_router)
api_router.include_router(memory_router)


@api_router.get("/health")
def api_health():
    return {"ok": True}


@api_router.get("/metrics", include_in_schema=False)
def api_metrics():
    return metrics_response()


app.include_router(api_router)
app.mount("/mcp", mcp_app)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return metrics_response()

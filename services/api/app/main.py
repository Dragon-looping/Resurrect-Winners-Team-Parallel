"""Entry point and application factory for the SETUVYUHA FastAPI service."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError

from app.auth.dependencies import require_api_access
from app.auth.operator import OPERATOR_KEY_HEADER, require_operator
from app.cases.router import cases_router
from app.clarification.router import clarification_router
from app.core.config import get_settings
from app.core.database import check_database_connectivity, reset_db_state
from app.inventory.engine import StockCalculationError
from app.procurement.router import procurement_router
from app.routes import (
    auth_router,
    events_router,
    feeds_router,
    health_router,
    inventory_router,
    network_router,
    offers_router,
    orders_router,
    plans_router,
    production_router,
    recovery_router,
    stock_router,
    stream_router,
)


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Check database connectivity on startup and release pooled connections on shutdown."""
    settings = get_settings()
    if settings.is_production and not settings.cors_origin_list:
        logger.warning("CORS_ORIGINS is empty; browsers on other origins cannot call this API.")
    ok, error_detail = check_database_connectivity()
    if not ok:
        logger.error("Startup database connectivity check failed: %s", error_detail)
    yield
    reset_db_state()


def _error(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail})


async def handle_stock_conflict(_request: Request, exc: StockCalculationError) -> JSONResponse:
    """Report a stock rule violation as a conflict instead of a server error."""
    return _error(status.HTTP_409_CONFLICT, str(exc))


async def handle_integrity_conflict(request: Request, exc: IntegrityError) -> JSONResponse:
    """Report a constraint violation without exposing SQL or parameters."""
    logger.warning(
        "Integrity conflict on %s %s: %s", request.method, request.url.path, type(exc.orig).__name__
    )
    return _error(
        status.HTTP_409_CONFLICT, "The request conflicts with existing data. Refresh and try again."
    )


async def handle_database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
    """Report database outages as temporary without exposing connection details."""
    logger.error(
        "Database unavailable on %s %s: %s", request.method, request.url.path, type(exc.orig).__name__
    )
    return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "Database temporarily unavailable. Try again.")


async def handle_unexpected_error(_request: Request, _exc: Exception) -> JSONResponse:
    """Return a consistent JSON body; the server logs the traceback."""
    return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "Internal server error.")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_title,
        description=settings.app_description,
        version=settings.app_version,
        docs_url=settings.docs_url if settings.docs_enabled else None,
        redoc_url=settings.redoc_url if settings.docs_enabled else None,
        openapi_url=settings.openapi_url if settings.docs_enabled else None,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Actor-Id",
            "X-Actor-Role",
            OPERATOR_KEY_HEADER,
        ],
    )

    application.add_exception_handler(StockCalculationError, handle_stock_conflict)
    application.add_exception_handler(IntegrityError, handle_integrity_conflict)
    application.add_exception_handler(OperationalError, handle_database_unavailable)
    application.add_exception_handler(Exception, handle_unexpected_error)

    # Mobile warehouse tokens may use shared routes; everything else is operator-only.
    shared = [Depends(require_api_access)]
    operator_only = [Depends(require_operator)]

    # Core backend routers from main
    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(network_router)
    application.include_router(events_router, dependencies=shared)
    application.include_router(inventory_router, dependencies=operator_only)
    application.include_router(feeds_router, dependencies=shared)
    application.include_router(stock_router, dependencies=shared)
    application.include_router(stream_router, dependencies=operator_only)
    application.include_router(orders_router, dependencies=shared)
    application.include_router(offers_router, dependencies=operator_only)
    application.include_router(plans_router, dependencies=operator_only)
    application.include_router(production_router, dependencies=operator_only)
    application.include_router(recovery_router, dependencies=operator_only)

    # P4 Case Steering & Clarification routers (root + /api compatibility mirror)
    application.include_router(cases_router, dependencies=operator_only)
    application.include_router(clarification_router, dependencies=operator_only)
    application.include_router(
        cases_router, prefix="/api", include_in_schema=False, dependencies=operator_only
    )
    application.include_router(
        clarification_router, prefix="/api", include_in_schema=False, dependencies=operator_only
    )

    # Branch 3 Procurement & Briefings router (root + /api compatibility mirror)
    application.include_router(procurement_router, dependencies=operator_only)
    application.include_router(
        procurement_router, prefix="/api", include_in_schema=False, dependencies=operator_only
    )

    return application


app = create_app()

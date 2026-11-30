"""FastAPI application factory.

The app is intentionally small: routers + uniform error handlers + the DB
handle on `app.state`. Everything that enforces security lives in
app/iam (who may call what) and app/repositories (which rows may be seen).
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.audit import router as audit_router
from app.api.contracts import router as contract_router
from app.api.quote_rules import router as quote_rule_router
from app.api.reviews import router as review_router
from app.core.errors import install_error_handlers
from app.db import make_engine, make_sessionmaker


def create_app(dsn: str | None = None) -> FastAPI:
    app = FastAPI(
        title="Document automation - permission matrix, data scope, audit log",
        version="0.1.0",
    )
    install_error_handlers(app)
    app.include_router(contract_router)
    app.include_router(quote_rule_router)
    app.include_router(review_router)
    app.include_router(audit_router)

    engine = make_engine(dsn)
    app.state.engine = engine
    app.state.session_factory = make_sessionmaker(engine)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "dialect": engine.dialect.name}

    return app

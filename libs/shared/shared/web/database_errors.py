"""HTTP mapping of unhandled database failures: 503 without internal details.

Imported only by services that own a database (it depends on SQLAlchemy).
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger("database.errors")


def register_database_error_handler(app: FastAPI, detail: str = "The service database is temporarily unavailable.") -> None:
    async def handle_database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
        logger.warning("database_error type=%s method=%s path=%s", type(error).__name__, request.method, request.url.path)
        return JSONResponse(status_code=503, content={"detail": detail})

    app.add_exception_handler(SQLAlchemyError, handle_database_error)

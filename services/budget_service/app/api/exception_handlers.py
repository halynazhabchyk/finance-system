"""Translate domain and database errors into HTTP responses."""

from fastapi import FastAPI

from shared.web.database_errors import register_database_error_handler
from shared.web.errors import register_domain_error_handler


def register_exception_handlers(app: FastAPI) -> None:
    register_domain_error_handler(app)
    register_database_error_handler(app, "The budget database is temporarily unavailable.")

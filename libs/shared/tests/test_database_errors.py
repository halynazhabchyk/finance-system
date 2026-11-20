"""Unhandled database failures become 503 without internal details."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from shared.web.database_errors import register_database_error_handler


def test_database_failure_is_503_without_details():
    app = FastAPI()

    @app.get("/items")
    def items():
        raise OperationalError("SELECT secret FROM table", {}, Exception("connection refused to 10.0.0.5"))

    register_database_error_handler(app, "The test database is temporarily unavailable.")

    response = TestClient(app).get("/items")

    assert response.status_code == 503
    assert response.json() == {"detail": "The test database is temporarily unavailable."}
    assert "10.0.0.5" not in response.text

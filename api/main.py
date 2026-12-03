"""Tiny in-memory API used as the system under test.

Two behaviours are deliberate, so the dashboard has something real to show:
- GET /orders/latest fails with 503 at FLAKY_RATE (default 0.25): a flaky dependency.
- GET /users accepts limit up to 100 although the spec says 50: known bug BUG-101.
"""

import os
import random
import re
import threading
import time

from fastapi import FastAPI, Header, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator

FLAKY_RATE = float(os.getenv("FLAKY_RATE", "0.25"))
API_KEY = os.getenv("API_KEY", "demo-key")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

app = FastAPI(title="Test target API", version="1.0.0")
_lock = threading.Lock()
_users: dict[int, dict] = {}
_next_id = 1


class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    email: str
    age: int = Field(ge=18, le=120)

    @field_validator("email")
    @classmethod
    def email_format(cls, value: str) -> str:
        if not EMAIL_RE.match(value):
            raise ValueError("invalid email")
        return value.lower()


def _add_user(user: UserIn) -> dict:
    global _next_id
    with _lock:
        if any(u["email"] == user.email for u in _users.values()):
            raise HTTPException(status_code=409, detail="Email already exists")
        record = {"id": _next_id, **user.model_dump()}
        _users[_next_id] = record
        _next_id += 1
        return record


for i in range(1, 13):
    _add_user(UserIn(name=f"Seed User {i}", email=f"seed{i}@example.com", age=20 + i))


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/users")
def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),  # BUG-101: spec says le=50
) -> dict:
    users = sorted(_users.values(), key=lambda u: u["id"])
    start = (page - 1) * limit
    return {"page": page, "limit": limit, "total": len(users), "data": users[start : start + limit]}


@app.get("/users/{user_id}")
def get_user(user_id: int) -> dict:
    if user_id not in _users:
        raise HTTPException(status_code=404, detail="User not found")
    return _users[user_id]


@app.post("/users", status_code=201)
def create_user(user: UserIn) -> dict:
    return _add_user(user)


@app.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, x_api_key: str | None = Header(default=None)) -> Response:
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
    with _lock:
        if _users.pop(user_id, None) is None:
            raise HTTPException(status_code=404, detail="User not found")
    return Response(status_code=204)


@app.get("/orders/latest")
def latest_order() -> dict:
    if random.random() < FLAKY_RATE:
        raise HTTPException(status_code=503, detail="Order service unavailable")
    return {"id": 1001, "status": "shipped", "total": 42.5}


@app.get("/reports/summary")
def report_summary() -> dict:
    time.sleep(random.uniform(0.3, 0.6))  # a deliberately slow endpoint
    return {"users": len(_users)}

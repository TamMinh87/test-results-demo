"""Tiny in-memory API used as the system under test.

Some behaviours are deliberate, so the dashboard has something real to show:
- GET /orders/latest fails with 503 at FLAKY_RATE (default 0.25): a flaky dependency.
- GET /reports/summary is slow, and about 1 call in 20 takes over a second: a mildly flaky timeout.
- GET /users accepts limit up to 100 although the spec says 50: known bug BUG-101.
"""

import os
import random
import re
import threading
import time
import uuid

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator

FLAKY_RATE = float(os.getenv("FLAKY_RATE", "0.25"))
SLOW_RATE = float(os.getenv("SLOW_RATE", "0.05"))
API_KEYS = {
    os.getenv("API_KEY", "demo-key"): "admin",
    os.getenv("VIEWER_API_KEY", "viewer-key"): "viewer",
}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ORDER_STATUSES = ("pending", "paid", "shipped", "cancelled")

app = FastAPI(title="Test target API", version="1.1.0")
_lock = threading.Lock()
_users: dict[int, dict] = {}
_idempotency: dict[str, tuple[dict, dict]] = {}  # key -> (request body, created user)
_next_id = 1
_orders = [
    {"id": 1001, "status": "shipped", "total": 42.5},
    {"id": 1002, "status": "paid", "total": 18.0},
    {"id": 1003, "status": "pending", "total": 99.9},
    {"id": 1004, "status": "shipped", "total": 7.25},
    {"id": 1005, "status": "cancelled", "total": 12.0},
]


def _check_email(value: str | None) -> str | None:
    if value is not None and not EMAIL_RE.match(value):
        raise ValueError("invalid email")
    return value.lower() if value else value


class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    email: str
    age: int = Field(ge=18, le=120)

    @field_validator("email")
    @classmethod
    def email_format(cls, value: str) -> str:
        return _check_email(value)


class UserPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    email: str | None = None
    age: int | None = Field(default=None, ge=18, le=120)

    @field_validator("email")
    @classmethod
    def email_format(cls, value: str | None) -> str | None:
        return _check_email(value)


def _email_taken(email: str, except_id: int | None = None) -> bool:
    return any(u["email"] == email and u["id"] != except_id for u in _users.values())


def _add_user(user: UserIn) -> dict:
    global _next_id
    with _lock:
        if _email_taken(user.email):
            raise HTTPException(status_code=409, detail="Email already exists")
        record = {"id": _next_id, **user.model_dump()}
        _users[_next_id] = record
        _next_id += 1
        return record


for i in range(1, 13):
    _add_user(UserIn(name=f"Seed User {i}", email=f"seed{i}@example.com", age=20 + i))


@app.middleware("http")
async def request_id(request: Request, call_next):
    """Echo X-Request-ID, or make one up, so a failing call can be traced in logs."""
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    return response


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": app.version}


@app.get("/users")
def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),  # BUG-101: spec says le=50
    sort: str = Query("id", pattern=r"^-?(id|name|age)$"),
    name: str | None = Query(None, description="case-insensitive 'contains' match"),
    min_age: int | None = Query(None, ge=0),
) -> dict:
    users = list(_users.values())
    if name:
        users = [u for u in users if name.lower() in u["name"].lower()]
    if min_age is not None:
        users = [u for u in users if u["age"] >= min_age]
    field = sort.lstrip("-")
    users.sort(key=lambda u: (u[field], u["id"]), reverse=sort.startswith("-"))
    start = (page - 1) * limit
    return {"page": page, "limit": limit, "total": len(users), "data": users[start : start + limit]}


@app.get("/users/{user_id}")
def get_user(user_id: int) -> dict:
    if user_id not in _users:
        raise HTTPException(status_code=404, detail="User not found")
    return _users[user_id]


@app.post("/users", status_code=201)
def create_user(
    user: UserIn, response: Response, idempotency_key: str | None = Header(default=None)
) -> dict:
    """With an Idempotency-Key header, retrying the same request returns the same user."""
    if idempotency_key is None:
        return _add_user(user)
    body = user.model_dump()
    with _lock:
        previous = _idempotency.get(idempotency_key)
    if previous is not None:
        if previous[0] != body:
            raise HTTPException(status_code=409, detail="Idempotency-Key reused with a different body")
        response.headers["Idempotent-Replayed"] = "true"
        return previous[1]
    record = _add_user(user)
    with _lock:
        _idempotency[idempotency_key] = (body, record)
    return record


@app.patch("/users/{user_id}")
def update_user(user_id: int, patch: UserPatch) -> dict:
    with _lock:
        if user_id not in _users:
            raise HTTPException(status_code=404, detail="User not found")
        changes = patch.model_dump(exclude_none=True)
        if "email" in changes and _email_taken(changes["email"], except_id=user_id):
            raise HTTPException(status_code=409, detail="Email already exists")
        _users[user_id].update(changes)
        return _users[user_id]


@app.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, x_api_key: str | None = Header(default=None)) -> Response:
    role = API_KEYS.get(x_api_key or "")
    if role is None:
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
    if role != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    with _lock:
        if _users.pop(user_id, None) is None:
            raise HTTPException(status_code=404, detail="User not found")
    return Response(status_code=204)


@app.get("/orders/latest")  # declared before /orders/{order_id} so "latest" is not parsed as an id
def latest_order() -> dict:
    if random.random() < FLAKY_RATE:
        raise HTTPException(status_code=503, detail="Order service unavailable")
    return _orders[0]


@app.get("/orders")
def list_orders(status: str | None = Query(None, pattern=f"^({'|'.join(ORDER_STATUSES)})$")) -> dict:
    orders = [o for o in _orders if status is None or o["status"] == status]
    return {"total": len(orders), "data": orders}


@app.get("/orders/{order_id}")
def get_order(order_id: int) -> dict:
    for order in _orders:
        if order["id"] == order_id:
            return order
    raise HTTPException(status_code=404, detail="Order not found")


@app.get("/reports/summary")
def report_summary() -> dict:
    # Usually 0.3-0.6 s; now and then over a second, which trips the 1 s budget in the tests.
    delay = random.uniform(1.05, 1.2) if random.random() < SLOW_RATE else random.uniform(0.3, 0.6)
    time.sleep(delay)
    return {"users": len(_users), "orders": len(_orders)}

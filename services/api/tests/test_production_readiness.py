"""Tests for production configuration, access control, and failure handling."""

from collections.abc import Iterator

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.auth.rate_limit import MAX_FAILURES, login_throttle
from app.auth.seed import seed_warehouse_accounts
from app.core.config import Settings, get_settings
from app.main import create_app

OPERATOR_KEY = "operator-key-for-tests-0123456789abcdef"
SIGNING_KEY = "signing-key-for-tests-0123456789abcdef"
OPERATOR = {"X-Operator-Key": OPERATOR_KEY}
ADMIN_ACTOR = {"X-Actor-Id": "mallory", "X-Actor-Role": "ADMINISTRATOR"}
PRODUCTION = {
    "app_env": "production",
    "database_url": "postgresql://user:pw@db.internal/app",
    "auth_secret_key": SIGNING_KEY,
    "operator_access_key": OPERATOR_KEY,
    "cors_origins": "https://setuvyuha.example",
}


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **{**PRODUCTION, **overrides})


@pytest.fixture(autouse=True)
def _clean_state() -> Iterator[None]:
    login_throttle.reset()
    yield
    login_throttle.reset()
    get_settings.cache_clear()


@pytest.fixture()
def operator_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configure an operator key as production does."""
    monkeypatch.setenv("OPERATOR_ACCESS_KEY", OPERATOR_KEY)
    monkeypatch.setenv("AUTH_SECRET_KEY", SIGNING_KEY)
    get_settings.cache_clear()


# --- Configuration -------------------------------------------------------------------


@pytest.mark.parametrize("scheme", ["postgres://", "postgresql://"])
def test_hosted_database_urls_use_installed_driver(scheme: str) -> None:
    settings = _settings(database_url=f"{scheme}user:pw@host:5432/db?sslmode=require")
    assert settings.database_url == "postgresql+psycopg://user:pw@host:5432/db?sslmode=require"


def test_valid_production_settings_disable_docs_and_limit_origins() -> None:
    settings = _settings(cors_origins="https://a.example/, https://b.example")
    assert settings.docs_enabled is False
    assert settings.cors_origin_list == ["https://a.example", "https://b.example"]
    assert _settings(cors_origins="").cors_origin_list == []


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"auth_secret_key": ""}, "AUTH_SECRET_KEY"),
        ({"operator_access_key": "short"}, "OPERATOR_ACCESS_KEY"),
        ({"cors_origins": "*"}, "CORS_ORIGINS"),
        ({"database_url": "sqlite:///:memory:"}, "DATABASE_URL"),
        ({"sql_echo": True}, "SQL_ECHO"),
    ],
)
def test_production_rejects_unsafe_settings(override: dict[str, object], message: str) -> None:
    with pytest.raises(ValidationError, match=message) as error:
        _settings(**override)
    assert SIGNING_KEY not in str(error.value)
    assert "user:pw" not in str(error.value)


def test_production_requires_explicit_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    values = {k: v for k, v in PRODUCTION.items() if k != "database_url"}
    with pytest.raises(ValidationError, match="DATABASE_URL must be set"):
        Settings(_env_file=None, **values)


def test_production_seeding_rejects_public_default_password(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in PRODUCTION.items():
        monkeypatch.setenv(name.upper(), value)
    monkeypatch.delenv("SETUVYUHA_SEED_WAREHOUSE_PASSWORD", raising=False)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError, match="SETUVYUHA_SEED_WAREHOUSE_PASSWORD"):
        seed_warehouse_accounts(db_session)


# --- Access control ------------------------------------------------------------------


def test_spoofed_role_cannot_reach_procurement(operator_gate: None, client: TestClient) -> None:
    for path in ("/procurement/dashboard", "/api/procurement/dashboard"):
        assert client.get(path, headers=ADMIN_ACTOR).status_code == 401
        wrong = client.get(path, headers={**ADMIN_ACTOR, "X-Operator-Key": "wrong"})
        assert wrong.status_code == 401
        assert client.get(path, headers={**ADMIN_ACTOR, **OPERATOR}).status_code == 200


# (method, path) pairs that are intentionally reachable without credentials.
PUBLIC_ROUTES = {
    ("GET", "/health"),
    ("GET", "/health/live"),
    ("GET", "/health/ready"),
    ("POST", "/auth/login"),
}


def test_every_other_route_requires_credentials(operator_gate: None, client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    checked = 0
    for path, operations in schema["paths"].items():
        for method in operations:
            if (method.upper(), path) in PUBLIC_ROUTES:
                continue
            url = path
            for parameter in operations[method].get("parameters", []):
                if parameter["in"] == "path":
                    url = url.replace("{" + parameter["name"] + "}", "1")
            response = client.request(method.upper(), url)
            assert response.status_code == 401, f"{method.upper()} {path} is open"
            checked += 1
    assert checked > 40


def test_warehouse_token_keeps_mobile_access_only(
    operator_gate: None, client: TestClient, db_session: Session
) -> None:
    seed_warehouse_accounts(db_session, default_password="TestPassword123!")
    login = client.post(
        "/auth/login", json={"login_id": "wh-udupi", "password": "TestPassword123!"}
    )
    token = {"Authorization": f"Bearer {login.json()['access_token']}"}
    for path in ("/stock", "/events", "/feeds/status", "/network/availability", "/orders"):
        assert client.get(path, headers=token).status_code == 200, path
    assert client.post("/orders/allocate", headers=token).status_code == 401
    assert client.post("/inventory/replay", headers=token).status_code == 401
    assert client.get("/events/quarantined", headers=token).status_code == 401
    assert client.get("/procurement/dashboard", headers={**token, **ADMIN_ACTOR}).status_code == 401
    # The web workspace keeps working after warehouse accounts are seeded.
    assert client.get("/orders", headers=OPERATOR).status_code == 200


def test_login_is_throttled_after_repeated_failures(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    seed_warehouse_accounts(db_session, default_password="TestPassword123!")
    monkeypatch.setattr("app.routes.auth.verify_password", lambda *_: False)
    attempt = {"login_id": "wh-udupi", "password": "nope"}
    codes = [client.post("/auth/login", json=attempt).status_code for _ in range(MAX_FAILURES)]
    assert set(codes) == {401}
    blocked = client.post("/auth/login", json=attempt)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    other = client.post("/auth/login", json={**attempt, "login_id": "wh-manipal"})
    assert other.status_code == 401


# --- CORS and failure handling -------------------------------------------------------


def test_cors_allows_only_configured_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://setuvyuha.example")
    get_settings.cache_clear()
    api = TestClient(create_app())
    preflight = {
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type,x-actor-id,x-actor-role,x-operator-key",
    }
    allowed = api.options("/orders", headers={"Origin": "https://setuvyuha.example", **preflight})
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "https://setuvyuha.example"
    denied = api.options("/orders", headers={"Origin": "https://evil.example", **preflight})
    assert "access-control-allow-origin" not in denied.headers


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (OperationalError("SELECT secret", {}, Exception("host=db password=x")), 503),
        (IntegrityError("INSERT secret", {}, Exception("secret")), 409),
        (RuntimeError("secret"), 500),
    ],
)
def test_failures_return_json_without_internals(
    monkeypatch: pytest.MonkeyPatch, error: Exception, expected: int
) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise error

    monkeypatch.setattr("app.routes.feeds.list_feed_statuses", fail)
    response = TestClient(create_app(), raise_server_exceptions=False).get("/feeds/status")
    assert response.status_code == expected
    assert set(response.json()) == {"detail"}
    assert "secret" not in response.text and "password" not in response.text


# --- Overdue orders ------------------------------------------------------------------


def test_overdue_orders_share_stock_without_double_allocation(
    client: TestClient, seeded_catalog: dict[str, object]
) -> None:
    """Orders past their deadline must see reservations made after that deadline."""
    plant_id = seeded_catalog["plants"]["Udupi"].id  # type: ignore[index]
    sku_id = seeded_catalog["skus"]["Electric fans"].id  # type: ignore[index]
    seeded = client.post(
        "/events",
        json={
            "source": "wms",
            "external_event_id": "overdue-1",
            "plant_id": plant_id,
            "sku_id": sku_id,
            "event_type": "STOCK_RECEIVED",
            "quantity": 30,
            "source_sequence": 1,
            "occurred_at": "2020-01-01T00:00:00Z",
        },
    )
    assert seeded.status_code == 201
    ids = []
    for number, day in (("OVERDUE-1", "02"), ("OVERDUE-2", "03")):
        order = client.post(
            "/orders",
            json={
                "order_number": number,
                "customer_name": "Late",
                "plant_id": plant_id,
                "sku_id": sku_id,
                "quantity": 20,
                "requested_delivery_date": f"2020-01-{day}T00:00:00Z",
            },
        )
        ids.append(order.json()["id"])

    assert client.post(f"/orders/allocate?plant_id={plant_id}&sku_id={sku_id}").status_code == 200
    allocated = [client.get(f"/orders/{i}").json()["allocated_quantity"] for i in ids]
    assert allocated == [20, 10]
    risk = {r["order_id"]: r for r in client.get("/orders/risk").json()}
    assert risk[ids[1]]["shortage_quantity"] == 10

"""Tests for opt-in demo data on a new deployment."""

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.demo_data import seed_demo_data


def test_demo_data_creates_future_orders_and_live_shortages_once(
    client: TestClient, db_session: Session
) -> None:
    assert seed_demo_data(db_session) is True
    orders = client.get("/orders").json()
    assert orders["total"] == 3
    now = datetime.now(timezone.utc)
    assert all(
        datetime.fromisoformat(o["agreed_delivery_date"]).replace(tzinfo=timezone.utc) > now
        for o in orders["items"]
    )
    actor = {"X-Actor-Id": "asha", "X-Actor-Role": "PROCUREMENT_OFFICER"}
    shortages = client.get("/procurement/shortages", headers=actor).json()
    assert sorted(s["shortage_quantity"] for s in shortages) == [5, 80]

    assert seed_demo_data(db_session) is False
    assert client.get("/orders").json()["total"] == 3
    assert client.get("/events").json()["total"] == 5


def test_demo_data_never_touches_a_database_in_use(
    client: TestClient, db_session: Session, seeded_catalog: dict[str, object]
) -> None:
    created = client.post(
        "/orders",
        json={
            "order_number": "REAL-1",
            "customer_name": "Real",
            "plant_id": seeded_catalog["plants"]["Udupi"].id,  # type: ignore[index]
            "sku_id": seeded_catalog["skus"]["Motors"].id,  # type: ignore[index]
            "quantity": 1,
            "requested_delivery_date": "2030-01-01T00:00:00Z",
        },
    )
    assert created.status_code == 201
    assert seed_demo_data(db_session) is False
    assert client.get("/orders").json()["total"] == 1

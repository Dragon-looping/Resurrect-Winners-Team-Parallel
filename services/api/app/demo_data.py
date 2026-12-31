"""Opt-in operational demo data for a new, empty deployment.

Run with `python -m app.demo_data`. It does nothing unless SEED_DEMO_DATA is true, and never
touches a database that already contains an order or an inventory event.
"""

from datetime import datetime, timedelta, timezone
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.fulfilment.recovery.demo import seed_godown_recovery_demo
from app.inventory.ingestion import ingest_event
from app.models import CustomerOrder, InventoryEvent
from app.models.enums import InventoryEventType
from app.schemas.event import InventoryEventCreate

# (plant, SKU, event type, quantity). Orders need 30 fans at Mangaluru, 15 motors at Udupi and
# 200 m of copper wire at Manipal, so the last two are short and Mangaluru has spare motors.
DEMO_STOCK: tuple[tuple[str, str, InventoryEventType, int], ...] = (
    ("Mangaluru", "Electric fans", InventoryEventType.STOCK_RECEIVED, 45),
    ("Mangaluru", "Motors", InventoryEventType.STOCK_RECEIVED, 20),
    ("Udupi", "Motors", InventoryEventType.STOCK_RECEIVED, 12),
    ("Udupi", "Motors", InventoryEventType.PHYSICAL_COUNT, 10),
    ("Manipal", "Copper wire", InventoryEventType.STOCK_RECEIVED, 120),
)


def seed_demo_data(db: Session) -> bool:
    """Seed stock, orders and recovery routes; return False if the database is in use."""
    in_use = (
        db.execute(select(CustomerOrder.id).limit(1)).first()
        or db.execute(select(InventoryEvent.id).limit(1)).first()
    )
    if in_use:
        return False

    now = datetime.now(timezone.utc)
    base = (now + timedelta(days=3)).replace(hour=10, minute=0, second=0, microsecond=0)
    catalog = seed_godown_recovery_demo(db, base_dt=base)["seeded"]["catalog"]  # type: ignore[index]
    for sequence, (plant, sku, event_type, quantity) in enumerate(DEMO_STOCK, start=1):
        ingest_event(
            db,
            InventoryEventCreate(
                source="demo-seed",
                external_event_id=f"demo-seed-{sequence}",
                plant_id=catalog["plants"][plant],
                sku_id=catalog["skus"][sku],
                event_type=event_type,
                quantity=quantity,
                source_sequence=sequence,
                occurred_at=now - timedelta(hours=len(DEMO_STOCK) + 1 - sequence),
            ),
        )
    return True


if __name__ == "__main__":
    if os.getenv("SEED_DEMO_DATA", "").strip().lower() not in {"1", "true", "yes", "on"}:
        print("SEED_DEMO_DATA is not enabled; no demo orders added.")
    else:
        from app.core.database import get_session_maker

        with get_session_maker()() as session:
            seeded = seed_demo_data(session)
        print("Added demo stock and orders." if seeded else "Database already in use; no demo orders added.")

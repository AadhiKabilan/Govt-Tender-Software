import os

from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite:///./test_gtis.db")

from src.main import app


def test_scan_tenders_and_clear_tenders():
    client = TestClient(app)

    response = client.post("/api/tenders/scan")
    assert response.status_code == 200
    payload = response.json()
    assert payload["created"] >= 1

    tenders = client.get("/api/tenders")
    assert tenders.status_code == 200
    assert len(tenders.json()) >= 1

    clear_response = client.delete("/api/tenders")
    assert clear_response.status_code == 200

    remaining = client.get("/api/tenders")
    assert remaining.status_code == 200
    assert remaining.json() == []


def test_inventory_delete_all():
    client = TestClient(app)

    create_response = client.post(
        "/api/inventory",
        json={"name": "Test Generator", "description": "Portable generator", "quantity": 2, "unit_price": 1500.0},
    )
    assert create_response.status_code == 200

    delete_response = client.delete("/api/inventory")
    assert delete_response.status_code == 200

    inventory = client.get("/api/inventory")
    assert inventory.status_code == 200
    assert inventory.json() == []

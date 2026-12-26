from fastapi.testclient import TestClient

from backend.app import main


def test_health_and_products(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        products = client.get("/api/products").json()
        assert len(products) == 6
        assert products[0]["stock"] >= 0


def test_order_success_and_failed_payment(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        client.get("/api/products")
        payload = {
            "name": "Demo Customer",
            "phone": "9876543210",
            "address": "12 Sample Street",
            "city": "Pune",
            "pin": "411001",
            "payment_method": "Demo UPI",
            "simulated_payment_result": "success",
            "items": [{"product_id": "whole-wheat", "grind": "Medium", "quantity": 2}],
        }
        response = client.post("/api/orders", json=payload)
        assert response.status_code == 201
        order = response.json()
        assert order["payment_status"] == "paid"
        assert order["subtotal"] == 156
        assert client.get(f"/api/orders/{order['order_id']}").status_code == 200

        payload["simulated_payment_result"] = "failed"
        failed = client.post("/api/orders", json=payload)
        assert failed.status_code == 201
        assert failed.json()["payment_status"] == "failed"


def test_admin_can_update_price_and_stock(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setenv("ADMIN_API_KEY", "test-key")
    with TestClient(main.app) as client:
        response = client.patch("/api/admin/products/whole-wheat", headers={"X-Admin-Key": "test-key"}, json={"price": 81, "stock": 12})
        assert response.status_code == 200
        assert response.json()["price"] == 81
        assert response.json()["stock"] == 12

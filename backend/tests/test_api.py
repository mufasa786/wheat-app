from fastapi.testclient import TestClient

from backend.app import main


def test_health_and_products(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        products = client.get("/api/products").json()
        assert len(products) == 22
        assert {p['category'] for p in products} >= {'Wheat', 'Rice', 'Millets', 'Other Cereals', 'Pseudocereals', 'Pulses & Legumes'}
        assert products[0]["stock"] >= 0


def test_order_success_and_failed_payment(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        client.get("/api/products")
        registration = client.post("/api/auth/register", json={
            "name": "Demo Customer",
            "email": "demo@example.com",
            "password": "correct-horse-123",
        })
        assert registration.status_code == 201
        assert client.get("/api/auth/me").json()["authenticated"] is True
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
        history = client.get("/api/account/orders")
        assert history.status_code == 200
        assert len(history.json()) == 1
        assert history.json()[0]["id"] == order["order_id"]

        payload["simulated_payment_result"] = "failed"
        failed = client.post("/api/orders", json=payload)
        assert failed.status_code == 201
        assert failed.json()["payment_status"] == "failed"



def test_account_authentication_and_duplicate_email(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        assert client.get("/api/account/orders").status_code == 401
        order_payload = {
            "name": "Guest", "phone": "9876543210", "address": "No address",
            "city": "Pune", "pin": "411001", "payment_method": "Demo UPI",
            "items": [{"product_id": "whole-wheat", "grind": "Medium", "quantity": 1}],
        }
        assert client.post("/api/orders", json=order_payload).status_code == 401
        payload = {"name": "New Customer", "email": "new@example.com", "password": "password-123"}
        assert client.post("/api/auth/register", json=payload).status_code == 201
        assert client.post("/api/auth/register", json=payload).status_code == 409
        assert client.post("/api/auth/logout").status_code == 200
        assert client.get("/api/auth/me").json()["authenticated"] is False
        assert client.post("/api/auth/login", json={"email": "new@example.com", "password": "password-123"}).status_code == 200
        assert client.post("/api/auth/login", json={"email": "new@example.com", "password": "wrong-password"}).status_code == 401


def test_admin_can_update_price_and_stock(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setenv("ADMIN_API_KEY", "test-key")
    with TestClient(main.app) as client:
        response = client.patch("/api/admin/products/whole-wheat", headers={"X-Admin-Key": "test-key"}, json={"price": 81, "stock": 12})
        assert response.status_code == 200
        assert response.json()["price"] == 81
        assert response.json()["stock"] == 12


def test_only_medium_fine_and_extra_fine_grinds_are_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as client:
        client.get("/api/products")
        assert client.post("/api/auth/register", json={
            "name": "Grind Tester", "email": "grind@example.com", "password": "password-123",
        }).status_code == 201
        payload = {
            "name": "Grind Tester", "phone": "9876543210", "address": "12 Sample Street",
            "city": "Pune", "pin": "411001", "payment_method": "Cash on delivery",
            "items": [{"product_id": "jowar", "grind": "Extra Fine", "quantity": 1}],
        }
        assert client.post("/api/orders", json=payload).status_code == 201
        payload["items"][0]["grind"] = "Coarse"
        assert client.post("/api/orders", json=payload).status_code == 422

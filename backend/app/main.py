from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("DATABASE_PATH", ROOT / "backend" / "data" / "store.db"))
DELIVERY_MINUTES = 30

SEED_PRODUCTS = [
    ("whole-wheat", "Stoneground Atta", "Wheat", 78, "🌾", "#eee4d0", "Hearty whole wheat with a naturally nutty flavour.", 40),
    ("durum", "Golden Durum", "Wheat", 92, "🌽", "#f2e5c6", "Golden, protein-rich wheat for pasta and breads.", 24),
    ("ragi", "Ragi Flour", "Millets", 86, "🫘", "#eadbd0", "Earthy finger millet, full of wholesome goodness.", 30),
    ("bajra", "Pearl Millet", "Millets", 72, "🌱", "#e7e6cd", "A rustic millet flour for nourishing everyday meals.", 28),
    ("rice", "Red Rice Flour", "Rice", 98, "🍚", "#f0ded5", "A gently sweet flour with a delicate, smooth texture.", 18),
    ("chickpea", "Chickpea Besan", "Pulses", 84, "🟡", "#f1e6c8", "A versatile, protein-packed favourite for your kitchen.", 35),
]

app = FastAPI(
    title="Wheat & Grain API",
    description="Portfolio demo API for a flour storefront. Payments are simulated.",
    version="1.0.0",
)


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    with closing(connect()) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL CHECK(price >= 0),
                emoji TEXT NOT NULL,
                bg TEXT NOT NULL,
                description TEXT NOT NULL,
                stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
                active INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                city TEXT NOT NULL,
                pin TEXT NOT NULL,
                subtotal INTEGER NOT NULL,
                payment_method TEXT NOT NULL,
                payment_status TEXT NOT NULL,
                payment_reference TEXT,
                status TEXT NOT NULL,
                delivery_eta_minutes INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                product_id TEXT NOT NULL,
                product_name TEXT NOT NULL,
                grind TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                unit_price INTEGER NOT NULL,
                line_total INTEGER NOT NULL
            );
            """
        )
        count = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if count == 0:
            db.executemany(
                """INSERT INTO products
                (id, name, category, price, emoji, bg, description, stock)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                SEED_PRODUCTS,
            )
        db.commit()


@app.on_event("startup")
def startup() -> None:
    init_db()


def require_admin(x_admin_key: str | None = Header(default=None)) -> None:
    expected = os.getenv("ADMIN_API_KEY")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin API is disabled until ADMIN_API_KEY is configured.")
    if x_admin_key != expected:
        raise HTTPException(status_code=401, detail="A valid X-Admin-Key header is required.")


def product_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "price": row["price"],
        "emoji": row["emoji"],
        "bg": row["bg"],
        "description": row["description"],
        "stock": row["stock"],
        "active": bool(row["active"]),
    }


class OrderItemIn(BaseModel):
    product_id: str
    grind: Literal["Coarse", "Medium", "Fine", "Extra fine"]
    quantity: int = Field(ge=1, le=20)


class OrderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=8, max_length=20)
    address: str = Field(min_length=5, max_length=180)
    city: str = Field(min_length=2, max_length=80)
    pin: str = Field(pattern=r"^\d{6}$")
    payment_method: Literal["Demo UPI", "Demo Card", "Cash on delivery"]
    simulated_payment_result: Literal["success", "failed"] = "success"
    items: list[OrderItemIn] = Field(min_length=1, max_length=30)


class ProductUpdate(BaseModel):
    price: int | None = Field(default=None, ge=0, le=100000)
    stock: int | None = Field(default=None, ge=0, le=100000)
    active: bool | None = None


class OrderStatusUpdate(BaseModel):
    status: Literal["confirmed", "preparing", "out_for_delivery", "delivered", "cancelled"]


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "application": "Wheat & Grain", "mode": "portfolio-demo"}


@app.get("/api/products")
def list_products() -> list[dict]:
    with closing(connect()) as db:
        rows = db.execute("SELECT * FROM products WHERE active = 1 ORDER BY name").fetchall()
    return [product_dict(row) for row in rows]


@app.get("/api/admin/products")
def admin_products(_: None = Depends(require_admin)) -> list[dict]:
    with closing(connect()) as db:
        rows = db.execute("SELECT * FROM products ORDER BY category, name").fetchall()
    return [product_dict(row) for row in rows]


@app.patch("/api/admin/products/{product_id}")
def update_product(product_id: str, changes: ProductUpdate, _: None = Depends(require_admin)) -> dict:
    updates = changes.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Provide at least one product field to update.")
    fields = []
    values = []
    for key, value in updates.items():
        fields.append(f"{key} = ?")
        values.append(int(value) if key == "active" and value is not None else value)
    values.append(product_id)
    with closing(connect()) as db:
        cursor = db.execute(f"UPDATE products SET {', '.join(fields)} WHERE id = ?", values)
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Product not found.")
        db.commit()
        row = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    return product_dict(row)


@app.post("/api/orders", status_code=201)
def create_order(order: OrderCreate) -> dict:
    order_id = f"WG-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.now(timezone.utc)
    subtotal = 0
    prepared_items = []

    with closing(connect()) as db:
        try:
            for item in order.items:
                product = db.execute(
                    "SELECT * FROM products WHERE id = ? AND active = 1",
                    (item.product_id,),
                ).fetchone()
                if product is None:
                    raise HTTPException(status_code=404, detail=f"Product '{item.product_id}' is unavailable.")
                if product["stock"] < item.quantity:
                    raise HTTPException(status_code=409, detail=f"Only {product['stock']} bag(s) of {product['name']} are in stock.")
                line_total = product["price"] * item.quantity
                subtotal += line_total
                prepared_items.append((item, product, line_total))

            is_cod = order.payment_method == "Cash on delivery"
            payment_succeeded = is_cod or order.simulated_payment_result == "success"
            payment_status = "pending" if is_cod else ("paid" if payment_succeeded else "failed")
            status = "confirmed" if payment_succeeded else "payment_failed"
            payment_reference = None if is_cod else f"DEMO-{uuid.uuid4().hex[:10].upper()}"

            db.execute(
                """INSERT INTO orders
                (id, customer_name, phone, address, city, pin, subtotal, payment_method,
                 payment_status, payment_reference, status, delivery_eta_minutes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    order_id, order.name.strip(), order.phone.strip(), order.address.strip(),
                    order.city.strip(), order.pin, subtotal, order.payment_method,
                    payment_status, payment_reference, status, DELIVERY_MINUTES,
                    now.isoformat(),
                ),
            )

            for item, product, line_total in prepared_items:
                db.execute(
                    """INSERT INTO order_items
                    (order_id, product_id, product_name, grind, quantity, unit_price, line_total)
                    VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (order_id, product["id"], product["name"], item.grind, item.quantity, product["price"], line_total),
                )
                if payment_succeeded:
                    db.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (item.quantity, product["id"]))
            db.commit()
        except Exception:
            db.rollback()
            raise

    return {
        "order_id": order_id,
        "subtotal": subtotal,
        "payment_status": payment_status,
        "payment_reference": payment_reference,
        "status": status,
        "delivery_eta_minutes": DELIVERY_MINUTES,
        "created_at": now.isoformat(),
        "message": "Demo payment successful." if payment_status == "paid" else (
            "Cash on delivery selected. Payment is due on delivery." if is_cod else "Demo payment failed. No stock was deducted."
        ),
    }


@app.get("/api/orders/{order_id}")
def get_order(order_id: str) -> dict:
    with closing(connect()) as db:
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found.")
        items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (order_id,)).fetchall()
    result = dict(order)
    result["items"] = [dict(item) for item in items]
    return result


@app.get("/api/admin/orders")
def admin_orders(_: None = Depends(require_admin)) -> list[dict]:
    with closing(connect()) as db:
        orders = db.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 100").fetchall()
        result = []
        for order in orders:
            row = dict(order)
            row["items"] = [
                dict(item) for item in db.execute(
                    "SELECT product_name, grind, quantity, line_total FROM order_items WHERE order_id = ?",
                    (order["id"],),
                ).fetchall()
            ]
            result.append(row)
    return result


@app.patch("/api/admin/orders/{order_id}")
def update_order_status(order_id: str, update: OrderStatusUpdate, _: None = Depends(require_admin)) -> dict:
    with closing(connect()) as db:
        cursor = db.execute("UPDATE orders SET status = ? WHERE id = ?", (update.status, order_id))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Order not found.")
        db.commit()
        row = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    return dict(row)


@app.get("/api/admin/summary")
def admin_summary(_: None = Depends(require_admin)) -> dict:
    with closing(connect()) as db:
        products = db.execute("SELECT COUNT(*) FROM products WHERE active = 1").fetchone()[0]
        low_stock = db.execute("SELECT COUNT(*) FROM products WHERE active = 1 AND stock <= 5").fetchone()[0]
        order_count = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        revenue = db.execute(
            "SELECT COALESCE(SUM(subtotal), 0) FROM orders WHERE payment_status = 'paid'"
        ).fetchone()[0]
        statuses = db.execute(
            "SELECT status, COUNT(*) AS count FROM orders GROUP BY status"
        ).fetchall()
    return {
        "active_products": products,
        "low_stock_products": low_stock,
        "total_orders": order_count,
        "paid_revenue": revenue,
        "orders_by_status": {row["status"]: row["count"] for row in statuses},
    }


@app.get("/admin", include_in_schema=False)
def admin_redirect() -> RedirectResponse:
    return RedirectResponse("/admin.html")


# Serve only the intended frontend assets. Do not expose backend source, the
# SQLite database, environment files, or repository metadata as static files.
@app.get("/", include_in_schema=False)
def storefront() -> FileResponse:
    return FileResponse(ROOT / "index.html")


@app.get("/{asset_name}", include_in_schema=False)
def frontend_asset(asset_name: str) -> FileResponse:
    allowed_assets = {"index.html", "admin.html", "admin.css", "admin.js"}
    if asset_name not in allowed_assets:
        raise HTTPException(status_code=404, detail="Asset not found.")
    return FileResponse(ROOT / asset_name)

from __future__ import annotations

import os
import re
import hashlib
import hmac
import secrets
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.middleware.sessions import SessionMiddleware

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("DATABASE_PATH", ROOT / "backend" / "data" / "store.db"))
DELIVERY_MINUTES = 30

SEED_PRODUCTS = [
    ("whole-wheat", "Stoneground Whole Wheat Atta", "Wheat", 78, "🌾", "#eee4d0", "Everyday gehun atta for soft rotis, chapatis and parathas.", 40),
    ("durum", "Golden Durum Wheat Flour", "Wheat", 92, "🌽", "#f2e5c6", "Golden durum wheat flour for breads, pasta and hearty bakes.", 24),
    ("rice-white", "Traditional White Rice Flour", "Rice", 90, "🍚", "#f2eee3", "Fine-textured rice flour for idiyappam, dosa, snacks and batters.", 25),
    ("rice-red", "Red Rice Flour", "Rice", 98, "🍚", "#f0ded5", "Nutty red rice flour for regional dishes, porridge and baking.", 18),
    ("rice-brown", "Brown Rice Flour", "Rice", 96, "🍚", "#e8d9c5", "Whole-grain brown rice flour for rotis, pancakes and baking.", 18),
    ("maize", "Makki Atta (Maize Flour)", "Other Cereals", 72, "🌽", "#f4e5b7", "Classic maize flour for makki ki roti and savoury preparations.", 28),
    ("barley", "Jau (Barley) Flour", "Other Cereals", 88, "🌾", "#e8dfc8", "Traditional barley flour for sattu blends, rotis and porridges.", 20),
    ("oats", "Oat Flour", "Other Cereals", 115, "🥣", "#eee6d8", "Mild oat flour for breakfast, pancakes and home baking.", 16),
    ("jowar", "Jowar (Sorghum) Flour", "Millets", 78, "🌱", "#e8e6d2", "A Maharashtra and Deccan favourite for bhakri and everyday meals.", 30),
    ("bajra", "Bajra (Pearl Millet) Flour", "Millets", 72, "🌱", "#e7e6cd", "Rustic pearl millet flour for bajra rotla, roti and khichdi.", 28),
    ("ragi", "Ragi (Finger Millet) Flour", "Millets", 86, "🫘", "#eadbd0", "Earthy nachni flour for ragi dosa, porridge, bhakri and baking.", 30),
    ("foxtail", "Kangni (Foxtail Millet) Flour", "Millets", 105, "🌾", "#e9e1c8", "Foxtail millet flour for regional rotis, dosa and savoury recipes.", 15),
    ("little-millet", "Kutki (Little Millet) Flour", "Millets", 105, "🌾", "#e6e3cf", "Little millet flour for traditional meals and gluten-free recipes.", 15),
    ("kodo", "Kodo Millet Flour", "Millets", 108, "🌾", "#e6ddc8", "Kodo millet flour for bhakri, dosa and everyday grain variety.", 14),
    ("barnyard", "Sawa (Barnyard Millet) Flour", "Millets", 108, "🌾", "#e8e4d3", "Barnyard millet flour, also known as jhangora or sanwa in different regions.", 14),
    ("proso", "Cheena (Proso Millet) Flour", "Millets", 105, "🌾", "#e8e2c9", "Proso millet flour for porridge, flatbreads and regional recipes.", 14),
    ("browntop", "Korale (Browntop Millet) Flour", "Millets", 110, "🌾", "#e4ddca", "Traditional browntop millet flour for millet-based meals.", 12),
    ("buckwheat", "Kuttu (Buckwheat) Flour", "Pseudocereals", 130, "🌰", "#eadfce", "Buckwheat flour commonly used in vrat recipes, rotis and pancakes.", 14),
    ("amaranth", "Rajgira (Amaranth) Flour", "Pseudocereals", 125, "🌿", "#e9dfd2", "Amaranth flour for vrat puri, laddoo, thalipeeth and baking.", 14),
    ("chickpea", "Besan (Chickpea Flour)", "Pulses & Legumes", 84, "🟡", "#f1e6c8", "Classic chana besan for pakoras, chilla, kadhi and batters.", 35),
    ("moong", "Moong Dal Flour", "Pulses & Legumes", 105, "🟢", "#e5e8cf", "Mung bean flour for chilla, savoury pancakes and snacks.", 16),
    ("urad", "Urad Dal Flour", "Pulses & Legumes", 110, "⚪", "#e8e2d7", "Black gram flour for traditional batters, papad and snacks.", 16),
]

app = FastAPI(
    title="Wheat & Grain API",
    description="Portfolio demo API for a flour storefront. Payments are simulated.",
    version="1.1.0",
)
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SESSION_SECRET", "local-development-only-change-before-deploy"),
    session_cookie="wg_session",
    same_site="lax",
    https_only=os.getenv("COOKIE_SECURE", "false").lower() == "true",
    max_age=60 * 60 * 24 * 14,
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

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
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
        order_columns = {row["name"] for row in db.execute("PRAGMA table_info(orders)").fetchall()}
        if "user_id" not in order_columns:
            db.execute("ALTER TABLE orders ADD COLUMN user_id TEXT REFERENCES users(id) ON DELETE SET NULL")

        # Insert any catalogue additions without overwriting stock or admin edits
        # already saved for existing products.
        db.executemany(
            """INSERT OR IGNORE INTO products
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
    grind: Literal["Medium", "Fine", "Extra Fine"]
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


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class ProductUpdate(BaseModel):
    price: int | None = Field(default=None, ge=0, le=100000)
    stock: int | None = Field(default=None, ge=0, le=100000)
    active: bool | None = None


class OrderStatusUpdate(BaseModel):
    status: Literal["confirmed", "preparing", "out_for_delivery", "delivered", "cancelled"]


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "application": "Wheat & Grain", "mode": "portfolio-demo"}


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    iterations = 260_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations_text, salt_hex, digest_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        calculated = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations_text)
        )
        return hmac.compare_digest(calculated.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def get_current_user(request: Request) -> dict | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    with closing(connect()) as db:
        row = db.execute("SELECT id, name, email, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        request.session.clear()
        return None
    return dict(row)


def require_user(request: Request) -> dict:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Please sign in to view your account.")
    return user


@app.post("/api/auth/register", status_code=201)
def register_account(data: RegisterIn, request: Request) -> dict:
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(status_code=422, detail="Enter a valid email address.")
    user_id = f"USR-{uuid.uuid4().hex[:12].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    with closing(connect()) as db:
        try:
            db.execute(
                "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, data.name.strip(), email, hash_password(data.password), created_at),
            )
            db.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
    request.session.clear()
    request.session["user_id"] = user_id
    return {"id": user_id, "name": data.name.strip(), "email": email, "created_at": created_at}


@app.post("/api/auth/login")
def login_account(data: LoginIn, request: Request) -> dict:
    email = data.email.strip().lower()
    with closing(connect()) as db:
        row = db.execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email,)).fetchone()
    if row is None or not verify_password(data.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    request.session.clear()
    request.session["user_id"] = row["id"]
    return {"id": row["id"], "name": row["name"], "email": row["email"], "created_at": row["created_at"]}


@app.post("/api/auth/logout")
def logout_account(request: Request) -> dict:
    request.session.clear()
    return {"message": "You have been signed out."}


@app.get("/api/auth/me")
def current_account(request: Request) -> dict:
    user = get_current_user(request)
    return {"authenticated": user is not None, "user": user}


@app.get("/api/account/orders")
def account_orders(user: dict = Depends(require_user)) -> list[dict]:
    with closing(connect()) as db:
        orders = db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
            (user["id"],),
        ).fetchall()
        result = []
        for order in orders:
            row = dict(order)
            row["items"] = [
                dict(item) for item in db.execute(
                    "SELECT product_name, grind, quantity, unit_price, line_total FROM order_items WHERE order_id = ?",
                    (order["id"],),
                ).fetchall()
            ]
            result.append(row)
    return result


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
def create_order(order: OrderCreate, request: Request) -> dict:
    current_user = require_user(request)
    user_id = current_user["id"]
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
                (id, user_id, customer_name, phone, address, city, pin, subtotal, payment_method,
                 payment_status, payment_reference, status, delivery_eta_minutes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    order_id, user_id, order.name.strip(), order.phone.strip(), order.address.strip(),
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
def get_order(order_id: str, user: dict = Depends(require_user)) -> dict:
    with closing(connect()) as db:
        order = db.execute(
            "SELECT * FROM orders WHERE id = ? AND user_id = ?", (order_id, user["id"])
        ).fetchone()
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

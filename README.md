# Wheat & Grain — Flour Storefront

A responsive flour storefront and full-stack portfolio demo. Customers can browse flour, choose a grind, manage a basket, enter delivery details, and place an order using a simulated payment flow. The delivery estimate is shown as 30 minutes and is illustrative only.

## Features

### Storefront
- Filter flour by category and search the catalogue.
- Choose a grind for each flour.
- Add products to a basket and change quantities.
- Checkout with customer name, phone, address, city and PIN code.
- Try simulated successful or failed payments, or cash on delivery.
- Receive a demo order reference and delivery estimate.

### Admin demo
- View order count, paid demo revenue and low-stock products.
- Update product prices and available stock.
- View recent demo orders and update order status.
- Admin API routes require the `X-Admin-Key` header.

### Customer accounts
- Create an account with name, email and password, or sign in to an existing account.
- Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes.
- A signed, HTTP-only session cookie keeps the customer signed in.
- Signed-in customers can view their own order history; order details are scoped to the account.
- Checkout is connected to an account when the customer is signed in.

### Backend
- FastAPI JSON API.
- SQLite persistence for products, stock, orders and order items.
- Stock validation during checkout.
- Failed simulated payments do not deduct stock.
- API tests with pytest.

## Tech stack
- Frontend: HTML, CSS and vanilla JavaScript
- Backend: Python, FastAPI and Pydantic
- Database: SQLite
- Tests: pytest and FastAPI TestClient

## Run locally

Use Python 3.10 or newer.

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   # Windows PowerShell
   .venv\Scripts\Activate.ps1
   # macOS / Linux
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r backend/requirements.txt
   ```

3. Configure an admin key:

   ```bash
4. Start the application from the repository root:

   ```bash
   uvicorn backend.app.main:app --reload
   ```

5. Open:
   - Storefront: <http://127.0.0.1:8000>
   - Admin dashboard: <http://127.0.0.1:8000/admin.html>
   - Interactive API docs: <http://127.0.0.1:8000/docs>
   - Health check: <http://127.0.0.1:8000/api/health>

The SQLite database is created automatically at `backend/data/store.db` on first startup. Set `DATABASE_PATH` to use another location.

## Run tests

```bash
pytest -q
```

## Main API routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/products` | Active catalogue |
| POST | `/api/auth/register` | Create a customer account |
| POST | `/api/auth/login` | Sign in |
| POST | `/api/auth/logout` | Sign out |
| GET | `/api/auth/me` | Current session |
| POST | `/api/orders` | Create a demo order |
| GET | `/api/account/orders` | Signed-in customer order history |
| GET | `/api/orders/{order_id}` | Read an order owned by the signed-in customer |
| GET | `/api/admin/summary` | Admin metrics |
| GET | `/api/admin/products` | Catalogue and stock |
| PATCH | `/api/admin/products/{product_id}` | Update price or stock |
| GET | `/api/admin/orders` | Recent orders |
| PATCH | `/api/admin/orders/{order_id}` | Update order status |

Admin API requests must include `X-Admin-Key: <ADMIN_API_KEY>`.

## Important demo limitations

- Payments are simulated. No real money is collected and no payment provider is connected.
- The admin shared key is a learning/demo access gate, not production-grade authentication or role-based access control.
- The 30-minute estimate is not calculated from a live delivery network and is not a delivery promise.
- Customer authentication is implemented for demonstration, but the default development `SESSION_SECRET` must be replaced for any hosted deployment.
- SQLite is suitable for local development only. Serverless hosting uses ephemeral filesystems; use a managed persistent PostgreSQL database before relying on hosted customer accounts or order history.
- This project is not configured for production handling of personal data. Before a real launch, add email verification, password reset, rate limiting, audit logs, payment-provider verification, HTTPS, database backups, privacy/legal notices, and delivery-area/ETA logic.

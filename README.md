# SpendWise – Cloud-based Personal Expense Tracker

A web application to record daily income and expenses, group them by category, set a monthly budget and see a financial summary from any internet-connected device.

**Stack:** HTML · CSS · JavaScript (frontend) · Python + Flask (backend) · PostgreSQL (database) · Render (cloud hosting)

---

## Features (mapped to the proposal)

| Proposal item | Where it's implemented |
|---|---|
| User authentication (sign up, login, logout), password encryption, data isolation | `spendwise/auth.py`, `User.set_password` in `models.py` (salted scrypt hash); every API query filters by `current_user.id` |
| Dashboard overview: total balance, monthly income, monthly expenses | `GET /api/summary`, stat cards in `dashboard.html` |
| Monthly budget | `PUT /api/budget`, budget card with progress bar |
| Add transaction (amount, category, date, description) | `POST /api/transactions`, "Add transaction" modal |
| View transactions: chronological table with search and filters | `GET /api/transactions` (search, type, category, month / date range, sort) |
| Update transaction | `PUT /api/transactions/<id>`, ✎ button |
| Delete transaction with automatic balance recalculation | `DELETE /api/transactions/<id>`; balance is always computed from stored rows |
| Categories (Food, Transport, Utilities, …) + custom categories | Seeded on sign-up; `POST /api/categories` |
| Input validation & security | Server-side validation in `api.py`, DB check constraints, CSRF protection, secure cookies, security headers |
| Data export / backup | `GET /api/transactions/export.csv` |
| Cloud deployment | `render.yaml` (web service + managed PostgreSQL) |

## Project structure

```
spendwise/
├── wsgi.py                  # entry point (gunicorn wsgi:app)
├── requirements.txt
├── render.yaml              # Render Blueprint: web service + PostgreSQL
├── Procfile                 # alternative start command
├── schema.sql               # PostgreSQL schema (reference; tables auto-create)
├── .env.example             # local environment variables template
├── spendwise/
│   ├── __init__.py          # app factory, login manager, CSRF, error handlers
│   ├── config.py            # settings from environment variables
│   ├── models.py            # User, Category, Transaction, Budget
│   ├── auth.py              # /register, /login, /logout
│   ├── views.py             # / and /dashboard pages
│   ├── api.py               # JSON REST API (CRUD, summary, budget, export)
│   ├── templates/           # base, login, register, dashboard (HTML)
│   └── static/
│       ├── css/style.css    # responsive styling
│       └── js/app.js        # dashboard logic (fetch API, table, modals, charts)
└── tests/test_app.py        # automated tests (pytest)
```

## Architecture (3-tier)

```
User (Web Browser)
   ↓ HTTPS
Presentation layer – HTML / CSS / JavaScript  (templates + static/)
   ↓ HTTP requests (JSON, CSRF-protected)
Application layer – Flask app on Render       (auth.py, api.py)
   ↓ secure DB connection (DATABASE_URL)
Data layer – managed PostgreSQL on Render     (users, transactions, categories, budgets)
```

## Run locally (VS Code)

```bash
cd spendwise
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env        # Windows  (macOS/Linux: cp .env.example .env)
python wsgi.py
```

Open http://127.0.0.1:5000 and create an account.
Without `DATABASE_URL`, the app uses a local SQLite file so you can start immediately. To use PostgreSQL locally, set `DATABASE_URL=postgresql://user:password@localhost:5432/spendwise` in `.env`.

Run the tests:

```bash
pip install pytest
pytest -q
```

## Deploy to Render

1. Push this folder to a GitHub repository:
   ```bash
   git init
   git add .
   git commit -m "SpendWise initial version"
   git branch -M main
   git remote add origin https://github.com/<your-username>/spendwise.git
   git push -u origin main
   ```
2. On [render.com](https://render.com): **New + → Blueprint**, then select the repository.
3. Render reads `render.yaml` and creates:
   - `spendwise-db` – a managed PostgreSQL database
   - `spendwise` – the Flask web service, with `DATABASE_URL` and a random `SECRET_KEY` set automatically
4. When the deploy finishes, open the `.onrender.com` URL. The tables are created on first start.

**Manual alternative:** create a PostgreSQL instance, then a Web Service with
build command `pip install -r requirements.txt`, start command `gunicorn wsgi:app`, and environment variables `DATABASE_URL` (the database's *Internal Database URL*) and `SECRET_KEY`.

> Note: Render's free PostgreSQL databases expire after a limited period and free web services sleep when idle (the first request after a pause is slow). Check Render's current plan limits before your demo, and use **Export CSV** to keep a copy of your data.

## REST API

All endpoints require login and return JSON. Write requests need the `X-CSRFToken` header (the dashboard sends it automatically).

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/summary?month=YYYY-MM` | Balance, monthly income/expense, category breakdown, 6-month trend, budget |
| GET | `/api/transactions` | List. Query: `search`, `type`, `category_id`, `month`, `start`, `end`, `sort=asc\|desc`, `limit` |
| GET | `/api/transactions/<id>` | One transaction |
| POST | `/api/transactions` | Create `{type, amount, date, category_id, description}` |
| PUT | `/api/transactions/<id>` | Update (full or partial) |
| DELETE | `/api/transactions/<id>` | Delete; returns the recalculated balance |
| GET | `/api/transactions/export.csv` | CSV download (same filters as the list) |
| GET | `/api/categories` | User's categories |
| POST | `/api/categories` | Create `{name, type}` |
| PUT | `/api/budget` | Set monthly budget `{month, amount}` (0 removes it) |
| GET | `/healthz` | Health check used by Render |

## Security measures

- Passwords stored only as salted scrypt hashes (Werkzeug); never in plain text.
- Every query is filtered by the logged-in user's ID; another user's records return 404.
- Server-side validation of amounts, dates, types and categories, plus database CHECK and UNIQUE constraints.
- CSRF tokens on all forms and API writes; `HttpOnly`, `SameSite=Lax` and (on Render) `Secure` cookies.
- User text is inserted with `textContent` / Jinja auto-escaping, which prevents XSS.
- Safe redirect after login (no open redirects), generic login error messages.
- Security headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
- CSV export escapes values that could run as spreadsheet formulas.

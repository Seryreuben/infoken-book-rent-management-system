# Infoken Book Rent System

Backend API for managing hard-copy book rentals, requests, pickups, returns, fees,
payments (cash and Chapa test mode), portal/SMS reminders, news, and staff dashboard totals.

## Tech Stack
- **Backend**: Django 5, Django REST Framework, SimpleJWT, `django-cors-headers`, `drf-spectacular`
- **Database**: PostgreSQL 16 (SQLite fallback for quick local dev)
- **Lint & Tests**: Ruff, Pytest (`pytest-django`)
- **CI/CD**: GitHub Actions (`.github/workflows/ci.yml`), Docker & Docker Compose

## Quick Start (Local Development)

1. **Create and activate a virtual environment**
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate
   ```

2. **Install dependencies**
   ```bash
   pip install -r src/backend/requirements-dev.txt
   ```

3. **Configure environment variables**
   Copy `.env.example` to `.env` and fill in your local values (never commit `.env`).
   Required variables:
   - `DJANGO_SECRET_KEY`
   - `DJANGO_DEBUG` (`True` for local dev)
   - `ALLOWED_HOSTS`
   - `DATABASE_URL` (optional locally; defaults to SQLite)
   - `CORS_ALLOWED_ORIGINS`
   - `FRONTEND_URL`
   - `CHAPA_SECRET_KEY`, `CHAPA_WEBHOOK_SECRET` (optional in local dev)
   - `SMS_API_KEY`, `SMS_SENDER_ID` (optional in local dev; prints SMS to console when unset)

4. **Run migrations & seed demo data**
   ```bash
   python src/backend/manage.py migrate
   python src/backend/manage.py seed_data
   ```

5. **Run the server**
   ```bash
   python src/backend/manage.py runserver
   ```
   Interactive API docs (Swagger UI): `http://localhost:8000/api/docs/`

## Demo Credentials (Local `DJANGO_DEBUG=True` Only)
| Role | ID Number | Password |
| --- | --- | --- |
| Admin | `ADMIN-1` | `Demo-pass-2026` |
| Lender | `LENDER-1` | `Demo-pass-2026` |
| Student | `STU-1` | `Demo-pass-2026` |
| Student | `STU-2` | `Demo-pass-2026` |

## Scheduled Management Commands
Both commands are idempotent (safe to run more than once):
```bash
# Run hourly: expires PENDING/APPROVED rentals older than 24 hours
python src/backend/manage.py expire_requests

# Run daily: sends DUE_SOON, DUE_TODAY and OVERDUE portal/SMS reminders
python src/backend/manage.py run_daily_jobs
```

**Production cron schedule** (Render/Railway Cron Jobs or Linux/Docker `cron`):
```cron
# Every hour (UTC)
0 * * * * python /app/manage.py expire_requests
# Daily at 06:00 Africa/Addis_Ababa (03:00 UTC)
0 3 * * * python /app/manage.py run_daily_jobs
```

## API Overview (`/api/v1/`)
- **Auth & Accounts**: `/auth/register/`, `/auth/login/`, `/auth/refresh/`,
  `/auth/change-password/`, `/auth/me/`, `/departments/`, `/students/`,
  `/students/{id}/`, `/students/{id}/reset-password/`, `/staff/`
- **Books & Copies**: `/books/`, `/books/{id}/`, `/books/{id}/copies/`, `/copies/{id}/`
- **Rentals & Dashboard**: `/rentals/`, `/rentals/walk-in/`, `/rentals/{id}/`,
  `/rentals/{id}/approve/`, `/rentals/{id}/reject/`, `/rentals/{id}/cancel/`,
  `/rentals/{id}/hand-over/`, `/rentals/{id}/return/`, `/dashboard/`
- **Payments**: `/rentals/{id}/payments/online/`, `/rentals/{id}/payments/cash/`,
  `/payments/`, `/payments/verify/{tx_ref}/`, `/payments/webhook/`
- **Notifications**: `/notifications/`, `/notifications/unread-count/`, `/notifications/{id}/read/`
- **News**: `/news/`, `/news/{id}/`

## Checks & Tests
```bash
ruff check .
python src/backend/manage.py makemigrations --check --dry-run
pytest
```

## Docker Deployment
```bash
docker compose up --build
```
The backend runs migrations automatically and serves via Gunicorn on port `8000`.

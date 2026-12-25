# Smart Retail Management Application

Single-shop retail management system (Tanzania context: `TZS`, `Africa/Dar_es_Salaam`, English & Swahili UI) built from **SDD v1.0 / v2.2**.

## Architecture

- **Backend (`backend/`)**: Modular monolith using **Python + FastAPI**, REST API versioned at `/api/v1` with OpenAPI docs, **PostgreSQL** as system of record, **Alembic** versioned migrations.
- **Mobile (`mobile/`)**: Flutter + Dart (Android-first) with Riverpod, GoRouter, Dio, local SQLite/Drift offline cache & queue, and English/Swahili localization. See [`mobile/README.md`](mobile/README.md).
- **Owner Web Dashboard (`web/`)**: Next.js + TypeScript dashboard for the owner, connected to the same backend API (products & barcode generation, sales, inventory, suppliers, employees, expenses, reports, sync and audit views).

## Implementation Roadmap Status

- [x] **Stage 1: Foundation** — Repository structure, backend modular monolith skeleton, PostgreSQL, Alembic migrations, health checks, Docker dev/staging setup, GitHub Actions CI.
- [x] **Stage 2: Authentication** (`identity` + `audit` modules) — Argon2id hashing, JWT access/reauth tokens, refresh-token rotation with reuse detection, server-side RBAC, owner employee management, immutable audit logs.
- [x] **SDD v2.2 Employee Accounts & Access** — Optional unique username login, employee profile fields (`created_by_user_id`, `last_login_at`, `account_status`), self-contained temporary credential handoff (generated once in owner-only responses with `Cache-Control: no-store`, enforced expiry window, mandatory first-login password change), employee activity audit API, expanded permission codes (`view_products`, `view_inventory`, `apply_discount`), and catalogue read permission gating. No email provider required.
- [x] **Stage 3: Catalogue & Units** (`catalogue` module) — Categories, units, products, per-product unit conversions (carton/box/piece) with optional pack `selling_price`, internal Code 128 barcode generation, manufacturer barcode assignment, and barcode resolution.
- [x] **Stage 4: Inventory & Purchasing** (`inventory`, `purchasing` modules) — Stock balances, append-only stock movements, reauthenticated audited adjustments, configurable low-stock/reorder levels, suppliers, purchase orders, and goods receiving converted to base units with weighted-average cost updates.
- [x] **Stage 5: POS Core** (`pos` module) — Current sale drafts, barcode and manual item entry converging on the same lines, authoritative server pricing/totals, permission-gated discounts, atomic completion with stock deduction, receipts, idempotency, and reauthenticated void/refund with compensating stock.
- [x] **Stage 6: Payments** (`payments` module) — Cash confirmation with tendered/change, pending electronic payment attempts for M-Pesa/Mixx by Yas/Airtel Money/HaloPesa/bank card, HMAC-SHA256 provider callbacks, owner reauthenticated reconciliation, split payments, atomic sale completion, and payment reversal on void/refund.
- [x] **Stage 7: Offline POS & Sync** (`sync` module) — Idempotent offline sale submission using client transaction IDs, retry replay, server revalidation of prices/totals/stock/payment allocations, conflict queues, offline payment handling, and owner conflict resolution.
- [x] **Stage 8: Owner Dashboard** (`finance` + reporting APIs) — Expense categories and operating expenses with audit trail, owner dashboard summary covering sales, payments by method, inventory/low-stock, purchases, expenses, employee activity and sync queue state.
- [x] **Stage 9: Reports & Email** (`reporting`, `notifications`, `scheduler` modules) — Persisted monthly reports from real data per SDD §14.2 (stock snapshots/movements, sales, payments, top products, categories, purchases, expenses, profitability, employee activity, exceptions), authenticated PDF download, PDF email attachments, DB-backed delivery outbox with retry/status tracking, optional SMTP owner email delivery, and an in-process DB-locked scheduler that auto-generates the previous month's report after the configured cut-off and retries due notifications.
- [x] **Stage 10: Hardening & Launch** — Reauthentication on sensitive actions, security headers middleware (CSP, HSTS in production-like environments, frame/referrer/permissions hardening), immutable audit query API, owner monitoring snapshot, backup/restore, reconciliation and incident-response runbook (`docs/OPERATIONS.md`), and automated tests.
- [x] **Mobile Foundation** (`mobile/`) — Flutter app shell with Stitch design tokens/theme (light & dark), bundled fonts, English/Swahili localization, route map + auth guards for all 15 Stitch screens, Dio API client with token refresh and backend error mapping, secure session store, Riverpod auth controller, Drift offline sales queue, sync service, shared widget kit, tests and Mobile CI. All 15 screens are implemented, plus owner management screens for inventory (adjust with reauthentication, reorder levels, stock history), suppliers, purchase orders (create, receive, cancel), expenses and monthly reports.

## Quick Start (Backend with Cloud PostgreSQL)

The backend uses a **managed cloud PostgreSQL database** (e.g. Aiven with `sslmode=require`) configured via `DATABASE_URL` in `backend/.env` — no local PostgreSQL Docker container is used.

```powershell
cd backend
Copy-Item .env.example .env
# Set DATABASE_URL in .env to your cloud PostgreSQL connection string
docker compose up --build
```

- API docs (dev only): `http://localhost:8000/docs`
- Liveness check: `http://localhost:8000/health`
- Readiness check (Cloud PostgreSQL): `http://localhost:8000/health/ready`
- API v1 status: `http://localhost:8000/api/v1/status`

### Stage 4–10 Backend Modules & Endpoints

- **Inventory & Purchasing**: `/inventory`, `/inventory/low-stock`, `/inventory/movements`, `/inventory/adjust`, `/inventory/{product_id}/reorder-level`; `/suppliers`, `/purchases`, `/purchases/{id}/receive`, `/purchases/{id}/cancel`.
- **POS & Payments**: `/sales`, `/sales/drafts`, `/sales/{id}/items`, `/sales/{id}/discount`, `/sales/{id}/complete`, `/sales/{id}/receipt`, `/sales/{id}/void`, `/sales/{id}/refund`; `/sales/{id}/payment-attempts`, `/sales/{id}/payments`, `/payments/{id}/provider-callback`, `/payments/{id}/reconcile`.
- **Offline Sync**: `/sync/sales`, `/sync/operations`, `/sync/operations/{id}`, `/sync/operations/{id}/resolve`.
- **Finance & Dashboard**: `/expense-categories`, `/expenses`, `/expenses/summary`, `/dashboard/summary`.
- **Reports, Notifications & Monitoring**: `/reports/monthly`, `/reports/monthly/generate`, `/reports/monthly/process-pending`, `/reports/monthly/{id}`, `/reports/monthly/{id}/retry`, `/reports/monthly/{id}/download`, `/notifications`, `/notifications/{id}/retry`, `/notifications/process-due`, `/scheduler/status`, `/scheduler/run`, `/monitoring/operations`, `/audit-logs`.
- **Swagger UI** includes pre-filled request examples and a Stage 4–9 testing walkthrough in the API description. Payment callbacks require `X-Provider-Signature` (HMAC-SHA256 of the raw body using `PAYMENT_CALLBACK_SECRET` or `SECRET_KEY`).

## Mobile App (Flutter)

All 15 Stitch screens are implemented in `mobile/`.

```powershell
cd mobile
flutter pub get
flutter gen-l10n
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000/api/v1
```

- The 15 Stitch screens are implemented in `lib/app/router.dart`.
- Backend URL, environment, currency and timezone are configurable via `--dart-define` (see [`mobile/README.md`](mobile/README.md)).
- Offline sales are stored in Drift/SQLite and drained through `POST /api/v1/sync/sales`.
- Debug Android builds allow cleartext HTTP to the local backend; release builds keep the platform default.

## Staging Environment

```powershell
cd backend
Copy-Item .env.staging.example .env.staging
# Fill in strong real secrets and staging cloud DATABASE_URL inside .env.staging
docker compose -f docker-compose.yml -f docker-compose.staging.yml --env-file .env.staging up --build -d
```

## Local Development (Without Docker)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
# Ensure backend/.env has your cloud DATABASE_URL
python -m alembic upgrade head
uvicorn app.main:app --reload
```

## Operations & Security

See [`docs/OPERATIONS.md`](docs/OPERATIONS.md) for backups/restore, manual payment reconciliation, offline conflict handling, report delivery, monitoring, security hardening and incident response.

## Lint & Tests

```powershell
cd backend
ruff check .
ruff format --check .
pytest
```

```powershell
cd mobile
flutter analyze
dart format --output=none --set-exit-if-changed lib test
flutter test
```

# Operations, Security & Incident Runbook

This runbook covers Stage 10 hardening operations for the Smart Retail backend: backups,
restores, payment reconciliation, report delivery, monitoring, and incident response.

## 1. Backups & Restore

The managed cloud PostgreSQL database is the authoritative system of record. Nothing in
the local `generated_reports/` directory is authoritative — report content is also stored
in the `reports.content` JSONB column and can be regenerated on demand.

### Backup before every migration/release

```powershell
# Use the pg_dump matching the server's major version.
pg_dump "$env:DATABASE_URL" --format=custom --no-owner --no-privileges `
  --file="backups/smart-retail-$(Get-Date -Format yyyyMMdd-HHmmss).dump"
```

- Schedule daily logical backups (or enable managed automated backups + PITR in the cloud
  provider).
- Store backups encrypted, outside the application host, and restrict access to the owner.
- Verify a backup restore at least monthly in a non-production database.

### Restore drill

```powershell
createdb smart_retail_restore
pg_restore --dbname="postgresql://USER:PASSWORD@HOST:PORT/smart_retail_restore" `
  --no-owner --clean --if-exists "backups/<backup>.dump"
python -m alembic current   # against the restored DATABASE_URL
pytest                      # application regression suite
```

### Migration safety

1. Take a backup immediately before `python -m alembic upgrade head`.
2. Review the migration diff; all operational migrations are additive.
3. Apply the migration during a low-traffic window.
4. Check `GET /health/ready`, then smoke-test login, catalogue, inventory and POS.
5. If rollback is required, downgrade only with owner approval and after confirming that
   the additive tables/columns can be safely dropped.

## 2. Manual Payment Reconciliation

Electronic payments (M-Pesa, Mixx by Yas, Airtel Money, HaloPesa, bank card) remain
`pending` until confirmed by a trusted source:

- **Provider callback (preferred):** `POST /api/v1/payments/{payment_id}/provider-callback`
  with header `X-Provider-Signature` = lowercase hex HMAC-SHA256 of the raw request body
  using `PAYMENT_CALLBACK_SECRET` (falls back to `SECRET_KEY` if unset). Callbacks are
  idempotent; mismatched amounts are rejected with `422`.
- **Owner reconciliation (fallback):** the owner verifies the payment against the provider
  statement/phone message and calls
  `POST /api/v1/payments/{payment_id}/reconcile` with `X-Reauth-Token` from
  `POST /api/v1/auth/reauthenticate`. The request records the note, status and audit entry.

Reconciliation procedure:

1. List the sale's payment attempts via `GET /api/v1/sales/{sale_id}/payments`.
2. Match `provider_reference` and `amount` with the provider statement.
3. If verified, reconcile as `confirmed`; if reversed/failed, reconcile as `failed` and
   re-take payment on the draft sale.
4. When confirmed allocations cover the amount due, the sale completes atomically and
   stock is deducted. If not, the sale remains a draft and remains editable.
5. Report unresolved exceptions using `GET /api/v1/monitoring/operations` (owner only).
6. Never mark a payment confirmed without a matching provider record. Every action is
   written to the immutable audit log (`GET /api/v1/audit-logs`).

## 3. Sales Corrections (Void / Refund)

- Completed sales are immutable; use `POST /api/v1/sales/{sale_id}/void` or `/refund` with
  `X-Reauth-Token` and a reason.
- Corrections reverse confirmed payments, fail pending attempts, and append compensating
  stock movements when `restock=true`.
- Draft sales can be discarded with `DELETE /api/v1/sales/{sale_id}` before payment.

## 4. Offline Sync Conflicts

- Offline devices submit queued sales to `POST /api/v1/sync/sales` with a unique
  `client_transaction_id` and idempotency key. Retries return the original result.
- Server revalidation detects price, total, stock and payment-allocation conflicts; these
  are stored as `conflict` with the original client payload intact.
- Owners resolve conflicts at `POST /api/v1/sync/operations/{operation_id}/resolve`
  (requires `X-Reauth-Token` from `POST /api/v1/auth/reauthenticate`):
  `approve` records the sale using current server prices (and requires
  `override_stock=true` to intentionally allow negative stock), `reject` marks the
  operation `failed` without recording a sale. Both actions require a reason and are
  audited.

## 5. Monthly Reports & Email Delivery

- Owners trigger report generation with `POST /api/v1/reports/monthly/generate`
  (`send_email=false` generates the dashboard report without queuing owner email).
- Report payloads follow SDD §14.2: stock opening/closing snapshots and movements, sales
  gross/discounts/refunds/net, payments by method/status, top products, category
  performance, purchases, expenses, profitability, employee activity and exceptions.
- Report content is persisted as JSONB for dashboard/mobile rendering, and the generated
  downloadable artifact is a formatted PDF under `REPORT_OUTPUT_DIR`; authenticated owners
  download it via `GET /api/v1/reports/monthly/{report_id}/download`. Legacy JSON artifacts
  are converted to PDF from persisted content on first download/retry. SMTP report emails
  attach the generated PDF.
- Delivery defaults to a self-contained database outbox (`EMAIL_DELIVERY_MODE=outbox`) and
  can be switched to SMTP with `SMTP_*` settings. Failed deliveries can be retried with
  `POST /api/v1/reports/monthly/{report_id}/retry` or
  `POST /api/v1/notifications/{notification_id}/retry`.
- If background processing is interrupted, owners can run
  `POST /api/v1/reports/monthly/process-pending` and
  `POST /api/v1/notifications/process-due`.

### Scheduled automation

The API process runs an in-process background scheduler (started in the FastAPI lifespan):

- Every `SCHEDULER_POLL_INTERVAL_SECONDS` (default 60s) it processes pending report jobs
  and delivers pending notifications whose retry backoff is due.
- After the monthly cut-off (`SCHEDULER_MONTHLY_REPORT_DAY` at
  `SCHEDULER_MONTHLY_REPORT_HOUR:SCHEDULER_MONTHLY_REPORT_MINUTE` in `APP_TIMEZONE`,
  default day 1 at 01:00), it idempotently requests the previous month's report for the
  owner (`send_email=true`; delivery follows `EMAIL_DELIVERY_MODE`). If the API was offline
  at the cut-off, the next cycle catches up for that previous month without duplicating an
  existing period.
- After notification retries, the linked report's `delivery_status` is refreshed
  (`pending` → `sent`/`failed`).
- A PostgreSQL session advisory lock ensures only one API worker runs a cycle at a time,
  and each stage isolates failures so one failing job never stops the loop.
- Owner visibility: `GET /api/v1/scheduler/status` shows configuration, loop state, last
  cycle result and counters; `POST /api/v1/scheduler/run` runs one cycle immediately (both
  owner-only).
- To disable the automatic loop in a worker or test environment, set
  `SCHEDULER_ENABLED=false` (the `test` environment disables it automatically). Manual
  report/notification endpoints remain available.

## 6. Monitoring & Health

- `GET /health` — liveness.
- `GET /health/ready` — PostgreSQL readiness (503 when unavailable).
- `GET /api/v1/monitoring/operations` — owner-only counts of pending/failed payments,
  notification backlog, report jobs and sync conflicts.
- All responses carry `X-Correlation-ID`; include it in incident reports and search
  structured logs for the same ID.

## 7. Security Hardening

- Exactly two roles: `owner` and `employee`. Employee management is owner-only; employees
  can only receive explicit permission codes, never employee/owner management.
- Temporary employee credentials are generated server-side, returned once in an owner-only
  `Cache-Control: no-store` response, expire by default in 24 hours
  (`TEMPORARY_PASSWORD_EXPIRE_HOURS`, 1–720), and force a password change before other
  protected endpoints are usable.
- Re-authentication (`X-Reauth-Token` from `POST /api/v1/auth/reauthenticate`) is required
  for price changes, pack-price/conversion changes, stock adjustments, void/refund,
  payment reconciliation, and sync conflict resolution.
- Security headers are applied globally: `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, CSP, and HSTS in
  staging/production. Swagger/OpenAPI is disabled when `APP_ENV=production`.
- Keep `SECRET_KEY` and `PAYMENT_CALLBACK_SECRET` strong (≥32 chars, random), rotate them
  if leaked, and never commit `.env` files. Configure `CORS_ORIGINS` narrowly.

## 8. Incident Response

1. **Detect:** alert on `/health/ready` failures, 5xx spikes, and monitoring backlog
   (pending payments/reports/notifications/sync conflicts).
2. **Contain:** if credentials are compromised, rotate `SECRET_KEY` (invalidates all JWT
   access/refresh tokens), rotate `PAYMENT_CALLBACK_SECRET`, deactivate affected employee
   accounts (`PATCH /api/v1/employees/{user_id}` with `is_active=false`), or permanently
   remove employees with no sales history (`DELETE /api/v1/employees/{user_id}`), and revoke
   sessions via logout/disable. Restrict network access if needed.
3. **Assess:** query `GET /api/v1/audit-logs` and structured logs using correlation IDs to
   determine affected actions (price changes, discounts, voids/refunds, stock adjustments,
   employee changes, report downloads).
4. **Preserve evidence:** export relevant audit rows and take a database backup before
   remediation. Do not delete audit records.
5. **Recover:** restore from a verified backup if data integrity is compromised; replay
   report/notification queues and reconcile electronic payments against provider
   statements. Confirm `/health/ready` and smoke-test login, catalogue, stock, POS,
   receipt and reports.
6. **Post-incident:** document timeline, root cause, affected data, corrective actions and
   preventive controls; rotate any secrets exposed during the incident and review
   permissions granted to employees.

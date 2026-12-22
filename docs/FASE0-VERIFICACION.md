# Fase 0 — Verificación de schema y entorno

Fecha: 2026-12-22

## Schema real (`/home/jai/theserene/prisma/schema.prisma`)

### ContactMessage
- `status String @default("pending")`
- `read Boolean @default(false)` ← **columna real de "leído"** (la app la marca con `data: { read: true }` en `src/app/api/admin/messages/route.ts`)
- `name`, `email`, `subject`, `message`, `createdAt` — todo lo necesario para el lead_monitor. **No ambiguo → Fase 4 procede** (filtro `read = false`).

### AnalysisJob
- `status String @default("PENDING")` — valores reales en código: `PENDING`, `PROCESSING`, `FAILED` (terminal, ver `src/lib/queue.ts:357` y `src/lib/analysis-jobs.ts`, `MAX_ATTEMPTS = 3`)
- `attempts Int @default(0)`, `leaseUntil DateTime?`, `createdAt`, `error`

### Payment
- `provider String @default("paypal")`, `status String @default("pending")`, `createdAt DateTime @default(now())` ✓
- Transfermóvil vive en `ManualPayment` (como ya usa el bot).

## requirements.txt
- `python-telegram-bot>=20.0` **sin extra `[job-queue]`** → se añade el extra en Fase 1.
- Probado en entorno limpio: `python-telegram-bot[job-queue]==22.8` + APScheduler 3.11.4 → `ApplicationBuilder().job_queue` disponible y `JobQueue.run_repeating` OK.

## bot.py / settings
- Handlers y run_polling OK; sin scheduler previo (correcto, se añade en Fase 1).
- `config/settings.py` ya carga `TELEGRAM_TOKEN`, `TELEGRAM_GROUP_ID`, `ADMIN_TELEGRAM_IDS`, `VALIDATOR_TELEGRAM_IDS`, `PAYPAL_TIMEOUT_MINUTES`, etc. Falta `QVAPAY_TIMEOUT_MINUTES` (se añade en Fase 3).

## Nota PTB v22
- PTB 22.x deprecó algunos helpers de JobQueue pero `run_repeating` sigue disponible; se usa ese.
- El builder sin `job_queue(...)` explícito crea el JobQueue por defecto si APScheduler está instalado.

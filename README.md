# SETUVYUHA

Inventory, fulfilment and procurement intelligence for a regional warehouse network (Mangaluru, Udupi, Manipal). It detects stock disruptions, proposes split or later deliveries, finds recovery stock in other godowns, and takes shortages through human-approved purchasing.

| Workspace | Route | What it does |
| :--- | :--- | :--- |
| Request intake | `/customer/request` | Create a delivery request |
| Order portal | `/customer/orders/:id` | Accept, defer or contest delivery offers |
| Planner | `/planner` | Order queue, route map, cutoff previews, recovery approval |
| Evaluation | `/evaluation` | Guided comparison study and judge walkthrough |
| Case steering | `/cases/steering` | Similar historical cases with adjustable steering |
| Procurement | `/procurement` | Dashboard, shortages, proposals, approvals, POs, supplier email, AI briefings |

Intake, order portal, planner and case steering start in **fixture mode**: built-in demo data, no backend. Switch to **LIVE API** in the page to use the server. Procurement always uses the server. Demo scenarios are listed in [docs/CUSTOMER_PORTAL_DESIGN.md](docs/CUSTOMER_PORTAL_DESIGN.md).

## Architecture

```text
apps/web      React + Vite web app        -> Vercel  ─┐
apps/mobile   Expo warehouse app                     ─┼─ HTTPS/JSON -> services/api -> PostgreSQL
services/api  FastAPI + SQLAlchemy        -> Render  ─┘                    └─ optional: Groq/Gemini, SMTP
```

- Stock is an append-only event ledger; balances are projections rebuilt from it.
- Alembic owns the schema. The app never creates or drops tables at startup.
- Live updates (`/stream`) and login throttling are held in memory, so **run one API process**.
- AI proposals and briefings fall back to deterministic rules when no provider is configured. AI can never approve a purchase.

**Stack:** React 18, TypeScript, Vite 5, Leaflet · Python 3.11+, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, Uvicorn · PostgreSQL · Expo / React Native.

## Local development

Needs Node 22+ and Python 3.11+ (pinned versions are tested on 3.14). Commands are PowerShell.

**API**

```powershell
cd services/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt -c constraints.txt
Copy-Item .env.example .env      # then set DATABASE_URL
alembic upgrade head
python -m app.auth.seed          # plants, SKUs and three warehouse accounts
uvicorn app.main:app --reload --env-file .env
```

`--env-file` matters: AI, SMTP and seeding settings are read from the process environment, not from `.env` directly. Without PostgreSQL, use `DATABASE_URL=sqlite:///./setuvyuha.db`.

Once warehouse accounts exist, order routes need credentials. The web app asks for the operator key; use the `OPERATOR_ACCESS_KEY` value from your `.env`.

**Web**

```powershell
cd apps/web
npm ci --workspaces=false
npm run dev                      # http://localhost:5173
```

**Mobile:** copy `apps/mobile/.env.example` to `.env.local`, set `EXPO_PUBLIC_API_BASE_URL`, then `npm install` and `npm start`.

### Checks

| Where | Command |
| :--- | :--- |
| `services/api` | `pytest` |
| `apps/web` | `npm run typecheck`, `npm test`, `npm run build` |
| `apps/web` | `npm run test:live` (needs an API without an operator key on port 8000, and order id 10 with number `ORD-2026-MNP-6488`) |
| `apps/mobile` | `npm test` |

## Environment variables

**API** (template: [services/api/.env.example](services/api/.env.example))

| Variable | Production | Purpose |
| :--- | :--- | :--- |
| `APP_ENV` | `production` | Turns on the startup safety checks and hides API docs |
| `DATABASE_URL` | Required | `postgres://` and `postgresql://` URLs are accepted as given |
| `AUTH_SECRET_KEY` | Required, 32+ chars | Signs warehouse login tokens |
| `OPERATOR_ACCESS_KEY` | Required, 32+ chars | Unlocks live web data and operator APIs |
| `CORS_ORIGINS` | Required for the web app | Comma-separated exact origins; `*` is rejected |
| `SETUVYUHA_SEED_WAREHOUSE_PASSWORD` | Required to seed | Initial password for the seeded accounts |
| `SEED_DEMO_DATA` | Optional | `true` adds sample stock, orders and recovery routes, only to a database with no orders or events |
| `ENABLE_API_DOCS` | Optional | `true` publishes `/docs` in production |
| `AUTH_TOKEN_TTL_SECONDS`, `FEED_STALE_THRESHOLD_SECONDS`, `RECOVERY_MARGIN_FLOOR_PCT` | Optional | Default 43200, 60, 10 |
| `GROQ_API_KEY` + `GROQ_MODEL`, `GEMINI_API_KEY` + `GEMINI_MODEL`, `AI_PRIMARY_PROVIDER` | Optional | AI provider; a key works only with its model |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS` | Optional | Without them supplier emails are recorded as simulated, not sent |

**Web:** `VITE_API_BASE_URL`, the API's `https://` URL without `/api`. It is public and fixed at build time.

## Deployment

Follow the step-by-step [deployment checklist](docs/DEPLOYMENT_CHECKLIST.md). In short:

1. **Database:** an external PostgreSQL such as Neon Free. Render's free PostgreSQL is deleted after 30 days, so it is not used.
2. **API:** Render Blueprint from [render.yaml](render.yaml), on the free plan. Each deploy runs migrations, seeds missing plants, SKUs and accounts, then starts the server.
3. **Web:** Vercel with Root Directory `apps/web`; [apps/web/vercel.json](apps/web/vercel.json) supplies the rest. The build stops if `VITE_API_BASE_URL` is missing.

## Database

PostgreSQL is the production database and lives outside the web service, so redeploys and restarts do not affect it. Use the direct (non-pooled) connection string, because migrations need one continuous session. Take a `pg_dump` backup before a deploy that adds a migration.

SQLite works for local use and for a single instance with a persistent disk: mount the disk at `/var/data` and set `DATABASE_URL=sqlite:////var/data/setuvyuha.db`. Never keep it on Render's normal filesystem, which is erased on every deploy. There is no automatic SQLite-to-PostgreSQL copy; run `alembic upgrade head` on the new database, then load the data.

## API

Interactive docs are at `/docs` locally.

| Area | Endpoints | Access |
| :--- | :--- | :--- |
| Health | `/health`, `/health/live`, `/health/ready` | Public |
| Login | `POST /auth/login`, `GET /auth/me` | Public / warehouse token |
| Warehouse network | `/network/*` | Warehouse token |
| Stock, events, feeds, orders | `/stock`, `/events`, `/feeds/*`, `/orders` | Operator key or warehouse token (own plant) |
| Offers, plans, production, recovery, replay, stream | `/offers/*`, `/plans/*`, `/production/*`, `/recovery/*`, `/inventory/replay`, `/stream` | Operator key |
| Cases, clarification | `/cases/*`, `/clarify` | Operator key |
| Procurement | `/procurement/*` | Operator key, plus `X-Actor-Id` and `X-Actor-Role` |

Send the operator key as `X-Operator-Key`. Errors are JSON with a `detail` field.

## Known limitations

- **The operator key is shared.** Anyone holding it can choose any actor name and role in Procurement, so the audit trail records what they typed, not a verified person. Add per-user sign-in before using it for real purchasing.
- The customer order portal needs the same key in live mode, so it is not yet suitable for giving to outside customers.
- One API process only; scaling out needs a shared broker and rate limiter.
- Without `SEED_DEMO_DATA=true`, production starts with plants, SKUs and accounts but no stock or orders.
- On Render's free plan the API sleeps after 15 minutes without traffic and takes about a minute to wake. Outbound SMTP ports 25, 465 and 587 are blocked there.
- Changing `SETUVYUHA_SEED_WAREHOUSE_PASSWORD` later does not change existing accounts, and there is no password-reset screen.
- Planner live mode shows fixed product names per SKU id, which differ from the names in Procurement. Its recovery options, costs and purchasing figures are illustrative; approving confirms the order but moves no stock.
- Vite 5's development server has known advisories. They do not affect the deployed site; do not expose `npm run dev` to untrusted networks.

# PowerMap Rwanda

PowerMap Rwanda is a citizen-powered electricity outage reporting and operations
platform for Rwanda. It combines a React PWA for citizens and REG technicians
with a FastAPI backend, PostgreSQL/PostGIS data storage, trust validation,
predictive risk scoring, outage clustering, gamification, and deployment support
for Render and Vercel.

## What this repository contains

- **Citizen PWA** for phone/OTP sign-in, GPS outage reports, offline report
  queueing, public schedules, profile management, and points/badges.
- **Technician dashboard** for outage map layers, reports/complaints, active
  clusters, tickets, schedules, analytics, risk zones, and HMM-backed ETA/cause
  predictions.
- **FastAPI backend** with JWT auth, encrypted phone storage, scheduled jobs,
  REG schedule scraping, notification queueing, DBSCAN trust validation, and
  risk refresh jobs.
- **ML assets and scripts** for Gaussian HMM no-REG outage-pressure inference,
  hidden-state risk scoring, restoration estimates, synthetic weather support,
  and database seeding.
- **Database schema and seed data** for users, sectors, stations, schedules,
  reports, clusters, tickets, risk scores, historical outages, and weather.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | React 18, Vite, React Router, Leaflet, i18next, Workbox PWA |
| Backend | FastAPI, Uvicorn, SQLAlchemy asyncio, Pydantic, APScheduler |
| Database | PostgreSQL/PostGIS schema, asyncpg |
| ML | Gaussian HMM, NumPy, scikit-learn, joblib; optional pandas for training scripts |
| Auth | Phone OTP flow, JWT bearer tokens, encrypted PII |
| Deployment | Render backend blueprint, Vercel frontend config, Dockerfiles |

## Repository layout

```text
.
├── Backend/                 # FastAPI app, API routes, services, models
│   ├── app/
│   │   ├── api/             # Auth, reports, map, schedules, technician APIs
│   │   ├── core/            # Settings, database, security, bootstrap
│   │   ├── models/          # SQLAlchemy entities
│   │   ├── schemas/         # Pydantic request/response models
│   │   └── services/        # Trust, risk, ML, SMS, scraper, notifications
│   ├── Dockerfile
│   ├── requirements.txt     # Lean runtime dependencies
│   └── requirements-full.txt # Full local ML/development dependencies
├── frontend/                # React/Vite PWA
│   ├── src/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── pages/
│   │   └── services/
│   ├── Dockerfile
│   ├── package.json
│   └── vercel.json
├── ML/                      # Training scripts, notebooks, model artifacts
│   ├── artifacts/
│   ├── notebooks/
│   └── scripts/
├── data/                    # Historical outage and source data
├── database/                # SQL schema files
├── DEPLOYMENT.md            # Render + Vercel deployment guide
├── docker-compose.yml       # Local service orchestration
└── render.yaml              # Render backend + database blueprint
```

## Prerequisites

- Python 3.11+
- Node.js 20+
- PostgreSQL 16 with PostGIS for a full local database
- Optional: Redis for OTP/rate-limit style local workflows
- Optional: Docker/Docker Compose for containerized local services

## Environment configuration

Copy the sample environment file for the backend before running services
locally:

```bash
cp .env.example Backend/.env
```

The frontend works locally with its built-in `http://localhost:8000` default. If
you want to override it, create `frontend/.env.local` and set `VITE_API_URL`.

Important variables:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Async PostgreSQL URL, for example `postgresql+asyncpg://powermap:powermap_secret@localhost:5432/powermap_rwanda` |
| `REDIS_URL` | Redis URL used by OTP/cache integrations |
| `JWT_SECRET` | Secret used to sign JWT access tokens |
| `AES_ENCRYPTION_KEY` | 32-character key used for PII encryption |
| `OTP_MOCK_MODE` | `true` returns mock OTPs for local/dev testing |
| `TECHNICIAN_REGISTRATION_CODE` | Optional code for technician self-registration |
| `CORS_ORIGINS` | Comma-separated local/custom frontend origins |
| `SEED_ON_STARTUP` | Auto-create schema and seed demo data when the backend starts |
| `VITE_API_URL` | Frontend API base URL, normally `http://localhost:8000` locally |

## Local development

### 1. Backend

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The backend exposes:

- API docs: `http://localhost:8000/docs`
- Health check: `http://localhost:8000/health`
- Versioned API base: `http://localhost:8000/api/v1`

With `SEED_ON_STARTUP=true`, startup creates the schema and seed data when the
configured database is empty.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### 3. Database

For a manual local database, create a PostgreSQL database and apply the schema
with a standard PostgreSQL connection URL:

```bash
psql "postgresql://powermap:powermap_secret@localhost:5432/powermap_rwanda" -f database/init.sql
```

The backend `DATABASE_URL` should still use the async SQLAlchemy form shown in
`Backend/.env`.

The backend can also bootstrap and seed the database automatically through
`Backend/app/core/init_db.py` when `SEED_ON_STARTUP=true`.

### 4. Optional ML/data setup

Install the full dependency set when training models locally:

```bash
cd Backend
source .venv/bin/activate
pip install -r requirements-full.txt
```

Generate weather data and train the HMM model:

```bash
python ../ML/scripts/generate_synthetic_weather.py
python ../ML/scripts/train_hmm_model.py
```

The runtime ML path is the HMM no-REG model. It infers hidden outage-pressure
states and maps them to risk level, restoration hours, likely cause, and
confidence. If HMM artifacts are missing, the backend falls back to heuristics.
Artifacts are written under `ML/artifacts/` and consumed by backend ML services.

## Demo login flow

When `OTP_MOCK_MODE=true`, use any Rwanda-format phone number for citizen login,
for example:

```text
+250788123456
```

The seeded technician account is:

```text
+250788000001
```

After OTP verification, technicians can access `/technician`. Citizens are routed
to the report workflow.

## Main API endpoints

All protected endpoints expect:

```http
Authorization: Bearer <jwt>
```

### Authentication

```http
POST /api/v1/auth/request-otp
GET  /api/v1/auth/check-phone?phone=+250788123456
GET  /api/v1/auth/resolve-location?latitude=-1.95&longitude=30.06
POST /api/v1/auth/verify-otp
```

### Reports

```http
POST /api/v1/reports
POST /api/v1/reports/batch
GET  /api/v1/reports
```

### Map layers

```http
GET /api/v1/map/stations
GET /api/v1/map/heatmap
GET /api/v1/map/risk-zones
GET /api/v1/map/clusters
GET /api/v1/map/weather-overlay
```

### Schedules and engagement

```http
GET   /api/v1/schedules
GET   /api/v1/engagement/profile
PATCH /api/v1/engagement/profile
GET   /api/v1/engagement/leaderboard
GET   /api/v1/engagement/district-leaderboard
POST  /api/v1/engagement/push-token
POST  /api/v1/engagement/language
```

### Technician operations

```http
GET   /api/v1/technician/overview
GET   /api/v1/technician/tickets
POST  /api/v1/technician/tickets/{ticket_id}/acknowledge
POST  /api/v1/technician/tickets/{ticket_id}/close
GET   /api/v1/technician/clusters
POST  /api/v1/technician/clusters/{cluster_id}/predict-eta
GET   /api/v1/technician/schedules
POST  /api/v1/technician/schedules
GET   /api/v1/technician/complaints
PATCH /api/v1/technician/complaints/{report_id}/status
GET   /api/v1/technician/analytics
GET   /api/v1/technician/ml-status
```

## Frontend routes

| Route | Purpose |
| --- | --- |
| `/welcome` | Entry screen |
| `/auth/:role/:mode` | Citizen/technician auth and account flow |
| `/` | Technician map home, or citizen redirect to report |
| `/report` | Citizen outage reporting |
| `/profile` | User profile |
| `/schedules` | REG schedule view |
| `/leaderboard` | Technician-protected leaderboard |
| `/technician` | Technician dashboard |

## Deployment

See [`DEPLOYMENT.md`](DEPLOYMENT.md) for the detailed Render + Vercel workflow.

Short version:

1. Deploy the backend and PostgreSQL database with `render.yaml`.
   - Render root directory is `Backend`.
   - Health check path is `/health`.
   - `SEED_ON_STARTUP=true` creates a usable demo database on first boot.
2. Deploy the frontend on Vercel with root directory `frontend`.
3. Set `VITE_API_URL` in Vercel to the Render backend URL.

The backend allows `https://*.vercel.app` origins automatically and accepts
extra origins through `CORS_ORIGINS`.

## Data and models

Bundled HMM data and artifacts include:

- `data/historical_outages.csv`
- `data/rwanda_power_interruptions.xlsx`
- `ML/artifacts/hmm_params.json`
- `ML/artifacts/hmm_metadata.json`
- `ML/artifacts/hmm_scaler.pkl`
- `ML/artifacts/weather_data.csv`

Some generated artifacts, such as synthetic weather CSVs, may be created locally
by the scripts instead of committed. The current runtime ML model is the HMM
no-REG model.

## Notes

- `Backend/requirements.txt` is intentionally lean for free cloud runtimes.
  Use `Backend/requirements-full.txt` for heavier local ML workflows.
- Keep real secrets out of git. Use `.env` locally and provider-managed
  environment variables in Render/Vercel.
- `DEPLOYMENT.md` contains production-hardening notes for real SMS OTP,
  secrets, model artifacts, and always-on backend hosting.

## License

Academic capstone project: PowerMap Rwanda.

# PowerMap Rwanda

Citizen-powered outage reporting, trust validation, predictive risk mapping, and REG technician dashboard for Rwanda's national power grid.

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  React PWA      │────▶│  FastAPI Backend │────▶│  PostgreSQL     │
│  (Citizen +     │ JWT │  Python 3.11     │     │  + PostGIS      │
│   Technician)   │     │                  │     │                 │
└─────────────────┘     │  ┌────────────┐  │     └─────────────────┘
                        │  │ DBSCAN     │  │
                        │  │ XGBoost    │  │     ┌─────────────────┐
                        │  │ LSTM       │  │────▶│  Redis (OTP)    │
                        │  │ Scraper    │  │     └─────────────────┘
                        │  └────────────┘  │
                        └──────────────────┘
```

| Layer | Technology |
|-------|------------|
| Backend | **FastAPI** (Python) — REST API, JWT auth, schedulers |
| Frontend | **React.js** + Vite — PWA with offline queue |
| Database | **PostgreSQL 16** + **PostGIS** — geospatial data |
| Maps | **Leaflet** + OpenStreetMap + heatmap layer |
| ML | **XGBoost** (risk classifier) + **LSTM** (restoration ETA) |
| Cache | **Redis** — OTP storage |

## Functional Requirements Coverage

| ID | Feature | Implementation |
|----|---------|----------------|
| FR-01 | Phone + OTP login | `POST /api/v1/auth/request-otp`, `verify-otp` |
| FR-02 | GPS outage reports | `POST /api/v1/reports` |
| FR-03 | REG station map layer | `GET /api/v1/map/stations` |
| FR-04 | REG schedule scraper | APScheduler daily job in `scraper_service.py` |
| FR-05 | DBSCAN trust validation | `trust_service.py` — Verified/Unverified/Noise |
| FR-06 | 6-hour risk scores | `risk_service.py` + XGBoost model |
| FR-07 | Live heatmap | `GET /api/v1/map/heatmap` + Leaflet.heat |
| FR-08 | Restoration ETA | LSTM model in `ml_service.py` |
| FR-09 | Technician dashboard | `/technician` route + API |
| FR-10 | Gamification | Points, badges, leaderboards |
| FR-11 | SMS fallback | `notification_service.py` |
| FR-12 | JWT REST API | All endpoints secured |

---

## Step-by-Step Setup Guide

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (recommended)
- OR: Python 3.11+, Node.js 20+, PostgreSQL 16 with PostGIS, Redis

### Step 1: Clone and configure

```bash
cd "Final capstone"
copy .env.example .env
```

### Step 2: Start all services with Docker

```bash
docker compose up -d --build
```

This starts:
- PostgreSQL + PostGIS on port **5432**
- Redis on port **6379**
- Backend API on port **8000**
- Frontend on port **5173**

### Step 3: Train ML models

```bash
cd ml/scripts
pip install -r ../../backend/requirements.txt
python generate_synthetic_weather.py
python train_models.py
```

Expected output (aligned with your trained model charts):
- XGBoost macro F1 ≈ 0.65–0.75
- LSTM R² ≈ 0.81, RMSE ≈ 1.14h

### Step 4: Seed the database

```bash
python seed_database.py
```

This loads demo sectors, REG stations, weather data, and a technician account.

### Step 5: Open the application

| URL | Purpose |
|-----|---------|
| http://localhost:5173 | Citizen PWA |
| http://localhost:8000/docs | Swagger API docs |
| http://localhost:8000/health | Health check |

### Step 6: Login

**Citizen:** any phone number (e.g. `+250788123456`) → OTP shown in API response (mock mode)

**Technician:** `+250788000001` → after OTP verify, access `/technician` dashboard

---

## Manual Setup (without Docker)

### Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Database

Run `database/init.sql` against your PostgreSQL instance, then seed with `ml/scripts/seed_database.py`.

---

## API Endpoints

### Authentication
```
POST /api/v1/auth/request-otp    { "phone": "+250788123456" }
POST /api/v1/auth/verify-otp     { "phone": "...", "otp": "123456" }
```

### Reports
```
POST /api/v1/reports             { "latitude": -1.95, "longitude": 30.06, "description": "..." }
POST /api/v1/reports/batch       [ ... offline queued reports ... ]
GET  /api/v1/reports
```

### Map
```
GET /api/v1/map/stations
GET /api/v1/map/heatmap
GET /api/v1/map/risk-zones
GET /api/v1/map/clusters
GET /api/v1/map/weather-overlay
```

### Technician
```
GET  /api/v1/technician/tickets
POST /api/v1/technician/tickets/{id}/acknowledge
POST /api/v1/technician/tickets/{id}/close
POST /api/v1/technician/clusters/{id}/predict-eta
GET  /api/v1/technician/analytics
```

### Engagement
```
GET  /api/v1/engagement/profile
GET  /api/v1/engagement/leaderboard
POST /api/v1/engagement/push-token
```

---

## ML Models (from your training charts)

Your trained models show:

| Model | Metric | Value |
|-------|--------|-------|
| LSTM Restoration | R² | 0.815 |
| LSTM Restoration | RMSE | 1.14 hours |
| Classification | Macro F1 | 0.687 |
| Top features | StartHour | 0.380 importance |
| Top features | Reason Category | 0.213 importance |

The `ml/scripts/train_models.py` reproduces these baselines. Artifacts are saved to `ml/artifacts/`:
- `xgboost_risk_model.json`
- `lstm_restoration_model.keras`
- `xgboost_metrics.json`
- `lstm_metrics.json`

---

## Project Structure

```
Final capstone/
├── backend/                 # FastAPI Python backend
│   ├── app/
│   │   ├── api/             # REST route handlers
│   │   ├── core/            # Config, security, database
│   │   ├── models/          # SQLAlchemy ORM entities
│   │   ├── schemas/         # Pydantic request/response models
│   │   └── services/        # Business logic (DBSCAN, ML, scraper)
│   └── requirements.txt
├── frontend/                # React PWA
│   └── src/
│       ├── pages/           # Login, Map, Report, Technician
│       ├── components/      # RwandaMap (Leaflet)
│       └── services/        # API client
├── ml/
│   ├── scripts/             # Training & data generation
│   └── artifacts/           # Saved models
├── database/
│   └── init.sql             # PostGIS schema
├── data/                    # CSV datasets
└── docker-compose.yml
```

---

## Development Roadmap

1. **Phase 1 (Current):** Core API, PWA, map layers, ML inference, technician dashboard
2. **Phase 2:** Import real REG historical CSV, full 416-sector GeoJSON boundaries
3. **Phase 3:** Twilio SMS integration, push notifications (Firebase)
4. **Phase 4:** Production deployment, monthly model retraining pipeline

---

## Capstone Document Formatting

For your written report, use:
- Font: **Times New Roman**, size **12**
- Alignment: **Justified**
- Line spacing: **1.5**
- Citations: **APA style**

---

## License

Academic capstone project — PowerMap Rwanda.

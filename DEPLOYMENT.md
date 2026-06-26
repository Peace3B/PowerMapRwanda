# Deploying PowerMap Rwanda

- **Backend (FastAPI) + PostgreSQL** → Render
- **Frontend (React PWA)** → Vercel

Deploy the backend first, then point the frontend at it.

---

## Part 1 — Backend on Render

### Option A: Blueprint (recommended, uses `render.yaml`)

1. Push this repo to GitHub (already done).
2. Go to https://dashboard.render.com → **New** → **Blueprint**.
3. Connect the repository `debby53/PowerMap-Rwanda`.
4. Render reads `render.yaml` and proposes:
   - `powermap-db` — free PostgreSQL
   - `powermap-backend` — free web service
5. Click **Apply**. Render will:
   - Create the database
   - Install `backend/requirements.txt`
   - Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - On first boot, the app **auto-creates the schema and seeds demo data**
6. When live, your API is at:
   `https://powermap-backend.onrender.com`
   Test it: open `https://powermap-backend.onrender.com/health`

### Option B: Manual setup

1. **New** → **PostgreSQL** (free). Copy its **Internal Connection String**.
2. **New** → **Web Service** → connect the repo.
   - Root Directory: `backend`
   - Runtime: Python 3
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health Check Path: `/health`
3. Add environment variables:

   | Key | Value |
   |-----|-------|
   | `DATABASE_URL` | (the Postgres connection string) |
   | `JWT_SECRET` | a long random string |
   | `AES_ENCRYPTION_KEY` | a 32-char string |
   | `OTP_MOCK_MODE` | `true` |
   | `SEED_ON_STARTUP` | `true` |
   | `PYTHON_VERSION` | `3.11.9` |

> The app accepts Render's `postgres://`/`postgresql://` URL and converts it to the
> async driver automatically. No PostGIS required.

**Note on the free tier:** the service sleeps after ~15 minutes of inactivity, so the
first request after idle takes ~30–50 seconds to wake up.

---

## Part 2 — Frontend on Vercel

1. Go to https://vercel.com → **Add New** → **Project**.
2. Import the repository `debby53/PowerMap-Rwanda`.
3. Configure the project:
   - **Root Directory:** `frontend`
   - Framework Preset: **Vite** (auto-detected)
   - Build Command: `npm run build` (auto)
   - Output Directory: `dist` (auto)
4. Add an Environment Variable:

   | Key | Value |
   |-----|-------|
   | `VITE_API_URL` | `https://powermap-backend.onrender.com` (your Render URL, no trailing slash) |

5. Click **Deploy**.
6. Your app will be live at `https://<your-project>.vercel.app`.

`vercel.json` already configures SPA routing so deep links like `/welcome`,
`/auth/citizen/signup`, and `/technician` work on refresh.

---

## Part 3 — Connect the two

- The backend automatically allows any `https://*.vercel.app` origin (CORS), so no
  extra config is needed for the default Vercel domain.
- If you add a **custom domain** on Vercel, add it to the backend's `CORS_ORIGINS`
  env var on Render (comma-separated) and redeploy.

---

## Verify the deployment

1. Open the Vercel URL → you should see the Welcome screen.
2. **Citizen → Create Account** with any phone (e.g. `+250791111111`).
   - OTP shows on screen (mock mode).
3. Submit a report; check the map heatmap.
4. **Technician → Sign In** with `+250788000001` (seeded automatically).

---

## Production hardening (optional)

| Concern | Action |
|---------|--------|
| Real SMS OTP | Set `OTP_MOCK_MODE=false` + Twilio vars on Render |
| Secrets | Rotate `JWT_SECRET` / `AES_ENCRYPTION_KEY`; never commit real `.env` |
| ML LSTM model | Train locally with `requirements-full.txt`, commit the `.keras` artifact |
| Always-on backend | Upgrade Render service from free to a paid instance |
| Database backups | Enable on a paid Render Postgres plan |

# Zellers

Zellers runs a React frontend and a FastAPI API backed by PostgreSQL.

## Local development and staging

1. In `backend/`, copy `.env.example` to `.env`. Set a PostgreSQL connection string and a randomly generated JWT secret of at least 32 bytes.
2. In `backend/`, install dependencies with `python -m pip install -r requirements.txt`, run `python migrate.py`, and start the API with `python -m uvicorn main:app --port 8000`.
3. In `client/`, run `npm ci` and `npm run dev`. Set `VITE_API_URL` before building for staging. Set `CORS_ALLOWED_ORIGINS` to the staging frontend origin.

Run `python migrate.py` as a release step before starting the API. For the backend container, its working directory already contains `migrate.py`. The first migration creates the schema on a fresh PostgreSQL database. On an existing database it checks for the required columns and fails if the database predates the baseline. Test an upgrade on a copy before using an existing database.

Use one API worker for staging. Set `UPLOAD_DIR` to a mounted persistent directory and copy any existing images required by the database into it. Use `/health` for liveness and `/ready` to check database access and the migration.

Checkout and paid boosts require Razorpay **test** credentials. Verification requires a captured payment. If a captured test payment lost its browser callback, run `python reconcile_payment.py <provider-order-id>` from `backend/`. If the listing is ineligible by the time you reconcile, review the captured payment for a refund in Razorpay. Automated reconciliation and a tested refund workflow are launch requirements.

## Checks

Run `npm run build` and `npm run lint` from `client/`. Run `python -m unittest test_checkout` from `backend/` with a migrated disposable PostgreSQL database. The integration test writes fixture records.

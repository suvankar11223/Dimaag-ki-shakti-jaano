# Architecture & CI/CD Design

## Application Architecture

Mental Health Pulse is a stateless ML inference web service built with FastAPI and a static HTML/CSS/JS frontend served from the same origin.

```text
Client Browser / API Caller
        │
        ▼ (HTTPS)
   Edge / Proxy (Vercel Fluid Compute or Container Reverse Proxy)
        │
        ▼
   FastAPI (`main:app` -> `app/main.py`)
     ├── Security & Observability Middleware
     │     ├── X-Request-ID correlation & structured JSON logs
     │     ├── Request body size guard (413 if > MAX_REQUEST_BODY_BYTES)
     │     ├── Sliding-window rate limiter on /api/predict & /predict
     │     └── Security headers (CSP, X-Frame-Options, nosniff, Referrer-Policy, HSTS)
     ├── Static Frontend (`/`, `/static/*` -> `app/static/`)
     ├── Health Probes (`/health`, `/health/live`, `/health/ready`, `/api/health`)
     └── Prediction Router (`/api/predict`, `/predict` -> `app/services/predictor.py`)
           └── Thread-safe cached scikit-learn Pipeline (`Mental_Health_Model.pkl`)
```

### Runtime & Dependencies

- **Python:** 3.11+ (`scikit-learn==1.6.1` pinned for `Mental_Health_Model.pkl` serialization compatibility).
- **Database / Workers / Queues:** None. All requests are stateless single-record inference calls.
- **Model Artifact:** `Mental_Health_Model.pkl` (`ColumnTransformer` + `RandomForestRegressor`, 29.2 MB) loaded during FastAPI lifespan startup.

## CI/CD Pipeline Architecture

1. **Pull Requests & Feature Pushes (`ci.yml`):**
   - `lint-and-typecheck`: Runs `ruff check .`, `ruff format --check .`, and `mypy app tests scripts`.
   - `test`: Runs `pytest` unit + integration suite, generates JUnit XML & Cobertura coverage artifacts, boots `uvicorn` on staging settings, and runs `scripts/smoke_test.py`.
   - `docker-build-and-scan`: Builds the multi-stage non-root Docker image, runs `scripts/smoke_test.py` against the live container, scans the image with Trivy, and exports an SPDX SBOM artifact.
2. **Security Scanning (`security.yml`):**
   - Runs on PRs, `main` pushes, and weekly schedule: `pip-audit` CVE check, TruffleHog verified secret scan, and CodeQL (`python` and `actions`).
3. **Staging Deployment (`deploy-staging.yml`):**
   - Runs on `main` pushes: verifies quality gates, pushes `:staging` and `:sha-<commit>` images to GHCR with build provenance attestation, and deploys/smoke-tests Vercel staging when configured.
4. **Production Deployment (`deploy-production.yml`) & Releases (`release.yml`):**
   - Triggered on published GitHub Releases (`v*.*.*`) or manually with `DEPLOY` confirmation under the protected `production` GitHub environment.
   - Publishes immutable digest-verified images to GHCR and deploys/smoke-tests production.
5. **Scheduled Maintenance (`maintenance.yml`):**
   - Weekly `pip-audit` and live `PRODUCTION_URL` health/smoke verification.

# Deployment & Operations Guide

## Environment Configuration

Copy `.env.example` to `.env` for local overrides. Never commit `.env` files.

| Variable | Scope | Default | Description |
|---|---|---|---|
| `ENVIRONMENT` | Runtime | `development` | `development`, `staging`, `production`, or `test` |
| `LOG_LEVEL` | Runtime | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `HOST` | Runtime | `127.0.0.1` | Bind host (`0.0.0.0` inside Docker containers) |
| `PORT` | Runtime | `8000` | Listen port |
| `MODEL_PATH` | Runtime | `Mental_Health_Model.pkl` | Path to serialized model file |
| `ALLOWED_ORIGINS` | Runtime | *(empty)* | Comma-separated CORS origins; empty keeps strict same-origin |
| `EXPOSE_DOCS` | Runtime | `true` | Toggle `/docs`, `/redoc`, `/openapi.json` |
| `MAX_REQUEST_BODY_BYTES` | Runtime | `16384` | Maximum request payload bytes before `413` |
| `RATE_LIMIT_ENABLED` | Runtime | `true` | Enable per-instance sliding-window rate limiter on prediction routes |
| `RATE_LIMIT_REQUESTS` | Runtime | `60` | Requests allowed per window |
| `RATE_LIMIT_WINDOW_SECONDS` | Runtime | `60` | Rate limit window duration |

## GitHub Actions Secrets & Variables

Configure in **Repository Settings -> Secrets and variables -> Actions** (and under the `production` / `staging` environments):

- **Secrets (only required if triggering Vercel CLI from GitHub Actions instead of Vercel Git Integration):**
  - `VERCEL_TOKEN`: Scoped Vercel personal/team token.
  - `VERCEL_ORG_ID`: Vercel Team/Org ID (`team_...`).
  - `VERCEL_PROJECT_ID`: Vercel Project ID (`prj_...`).
  - `VERCEL_AUTOMATION_BYPASS_SECRET`: Optional bypass secret for protected preview deployments.
- **Variables:**
  - `STAGING_URL`: Staging base URL for automated smoke checks.
  - `PRODUCTION_URL`: Production base URL for post-deploy and weekly maintenance checks.

## Local Container Deployment

```powershell
docker compose up --build -d
python scripts/smoke_test.py --base-url http://127.0.0.1:8000
```

## Vercel Deployment

The repository includes `vercel.json` and `pyproject.toml` (`[tool.vercel] entrypoint = "main:app"`).
- **Preview / Staging:** Any push to a non-production branch creates a preview deployment.
- **Production:** Merges to `main` (or `vercel deploy --prod`) promote to production.
- **Bundle Size Caveat:** `scikit-learn`, `numpy`, `pandas`, `scipy`, and `Mental_Health_Model.pkl` (29.2 MB) are substantial; `vercel.json` excludes tests, docs, CI files, and Docker files from the serverless bundle. If dependencies ever exceed Vercel's Python function bundle limit, deploy the GHCR container image (`Dockerfile`) to a container host (Render, Fly.io, Cloud Run, or Railway).

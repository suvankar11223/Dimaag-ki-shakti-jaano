# Operations, Monitoring & Disaster Recovery Runbook

## Health & Readiness Endpoints

- `GET /health/live`: Liveness probe. Always returns `200 {"status": "alive"}` while the ASGI process is responsive.
- `GET /health/ready`: Readiness probe. Returns `200 {"status": "ready", "model_loaded": true}` when `Mental_Health_Model.pkl` is loaded, or `503 {"status": "not_ready", "model_loaded": false}` otherwise.
- `GET /health`: Detailed status including `environment` and `version`.
- `GET /api/health`: Frontend compatibility endpoint (`200` when ready, `503` when degraded).

## Observability & Alerting

- Application logs emit single-line JSON to `stdout` with `timestamp`, `level`, `request_id`, `method`, `path`, `status_code`, `duration_ms`, and `client_ip` (never user survey inputs).
- Recommended alert thresholds:
  - Availability: `/health/ready` != `200` for > 2 minutes.
  - Error rate: 5xx responses > 1% over 5 minutes.
  - Latency: p95 `/api/predict` > 1000 ms over 5 minutes.
- Weekly scheduled checks (`maintenance.yml`) run `pip-audit` and probe `PRODUCTION_URL`. GitHub Actions cron schedules are best-effort and may be delayed during peak load.

## Rollback Procedures

### 1. Vercel Deployment Rollback
1. Open the Vercel project Deployments tab (or use Vercel CLI / MCP `list_deployments`).
2. Identify the last known-good production deployment ID (`dpl_...`) and commit SHA.
3. Promote/redeploy the known-good deployment, or run `git revert <bad-sha>` and push to `main`.
4. Verify with `python scripts/smoke_test.py --base-url <PRODUCTION_URL>`.

### 2. Container Image Rollback (GHCR)
1. Identify the last known-good immutable image digest (`ghcr.io/suvankar11223/dimaag-ki-shakti-jaano@sha256:...`) from the `Deploy Production` or `Release` workflow output.
2. Pull and deploy that exact digest on the container host (never rely on mutable `:latest` tags).
3. Confirm `/health/ready` returns `200` and run `scripts/smoke_test.py`.

### 3. Model Artifact Recovery
- `Mental_Health_Model.pkl` is tracked in Git (SHA256: `9B3E2DA7F3267B454886598BD2C144E128D2D42C0706E21CC4FFDD13E8633DBD`) and requires `scikit-learn==1.6.1`.
- If a model update causes `503` on `/health/ready` or prediction anomalies, revert `Mental_Health_Model.pkl` and `requirements.txt` together to the last verified commit SHA.

## Troubleshooting Common Failures

| Symptom | Likely Cause | Action |
|---|---|---|
| `/health/ready` returns `503` | `MODEL_PATH` missing or `scikit-learn` version mismatch | Verify `Mental_Health_Model.pkl` exists and `scikit-learn==1.6.1` is installed |
| `413 Payload Too Large` | Request exceeds `MAX_REQUEST_BODY_BYTES` | Confirm payload size; adjust `MAX_REQUEST_BODY_BYTES` if legitimate |
| `429 Too Many Requests` | Client exceeded `RATE_LIMIT_REQUESTS` in window | Check `Retry-After` header or tune rate-limit env vars |
| `gh` CLI returns 401 locally | Stale `GITHUB_TOKEN` env var overriding keyring | Clear `$env:GITHUB_TOKEN` in shell session |

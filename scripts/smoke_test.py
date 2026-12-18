"""Production-safe smoke test suite for local, container, staging, and production targets."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

SAMPLE_PAYLOAD: dict[str, Any] = {
    "age": 21,
    "gender": "Female",
    "country": "India",
    "academic_level": "Undergraduate",
    "most_used_platform": "Instagram",
    "purpose_of_use": "Education",
    "avg_daily_usage_hours": 4.0,
    "daily_unlocks": 134,
    "study_hours": 4.5,
    "physical_activity_hours": 1.0,
    "sleep_hours_per_night": 7.0,
    "stress_level": "Medium",
}


def _request(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], bytes]:
    req_headers = dict(headers or {})
    data: bytes | None = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers["Content-Type"] = "application/json"
        req_headers["Accept"] = "application/json"
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()), exc.read()


def run_smoke_tests(base_url: str, bypass_secret: str | None = None) -> None:
    base = base_url.rstrip("/")
    extra_headers: dict[str, str] = {}
    if bypass_secret:
        extra_headers["x-vercel-protection-bypass"] = bypass_secret

    checks: list[tuple[str, int, dict[str, str] | None]] = [
        ("/health/live", 200, None),
        ("/health/ready", 200, None),
        ("/api/health", 200, None),
        ("/", 200, None),
        ("/static/style.css", 200, None),
        ("/static/script.js", 200, None),
    ]

    for path, expected_status, _ in checks:
        status, resp_headers, body = _request(f"{base}{path}", headers=extra_headers)
        if status != expected_status:
            raise AssertionError(
                f"GET {path} returned {status}, expected {expected_status}: {body[:300]!r}"
            )
        header_keys = {k.lower(): v for k, v in resp_headers.items()}
        if header_keys.get("x-content-type-options") != "nosniff":
            raise AssertionError(f"GET {path} missing X-Content-Type-Options: nosniff")
        print(f"PASS GET {path} -> {status}")

    status, _, body = _request(
        f"{base}/api/predict",
        method="POST",
        payload=SAMPLE_PAYLOAD,
        headers=extra_headers,
    )
    if status != 200:
        raise AssertionError(f"POST /api/predict returned {status}: {body[:300]!r}")
    data = json.loads(body.decode("utf-8"))
    score = data.get("predicted_mental_health_score")
    if not isinstance(score, int | float) or not (0.0 <= float(score) <= 10.0):
        raise AssertionError(f"Unexpected prediction response: {data!r}")
    print(f"PASS POST /api/predict -> {status} score={score}")

    bad_status, _, _ = _request(
        f"{base}/api/predict",
        method="POST",
        payload={**SAMPLE_PAYLOAD, "age": -5},
        headers=extra_headers,
    )
    if bad_status != 422:
        raise AssertionError(f"Invalid payload expected 422, got {bad_status}")
    print(f"PASS POST /api/predict (invalid input) -> {bad_status}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run HTTP smoke checks against a deployment.")
    parser.add_argument("--base-url", required=True, help="Target base URL (e.g. https://...)")
    parser.add_argument(
        "--bypass-secret",
        default=os.getenv("VERCEL_AUTOMATION_BYPASS_SECRET"),
        help="Optional Vercel deployment protection bypass secret",
    )
    args = parser.parse_args()
    try:
        run_smoke_tests(args.base_url, args.bypass_secret)
    except Exception as exc:
        print(f"SMOKE TEST FAILED: {exc}", file=sys.stderr)
        return 1
    print("ALL SMOKE CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

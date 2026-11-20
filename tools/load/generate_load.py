"""Traffic for the monitoring demo: requests to User, Budget and Report Service through Traefik.

With a token (LOAD_TEST_TOKEN or --token) the requests succeed; a share of requests is sent
without a token and gets 401, so the error panels are not empty. 5xx: stop PostgreSQL while
the script runs (docker compose stop postgres), then start it again.

Usage (from the project root):
    $env:LOAD_TEST_TOKEN = "<access token from Swagger>"
    .\\.venv\\Scripts\\python.exe tools\\load\\generate_load.py --duration 120 --concurrency 5
"""

from __future__ import annotations

import argparse
import asyncio
import os
import random
import time
from collections import Counter
from datetime import date

import httpx
import jwt


def endpoints(subject: str | None) -> list[str]:
    today = date.today()
    paths = ["/api/budgets", f"/api/reports/monthly/{today.year}/{today.month}", f"/api/reports/annual/{today.year}"]
    if subject:
        paths.append(f"/api/users/{subject}")
    return paths


async def worker(client: httpx.AsyncClient, token: str | None, paths: list[str], unauthenticated_share: float,
                 stop_at: float, statuses: Counter) -> None:
    while time.monotonic() < stop_at:
        path = random.choice(paths)
        headers = {}
        if token and random.random() >= unauthenticated_share:
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = await client.get(path, headers=headers)
            statuses[response.status_code] += 1
        except httpx.HTTPError as error:
            statuses[type(error).__name__] += 1
        await asyncio.sleep(random.uniform(0.05, 0.3))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gateway", default=os.getenv("GATEWAY_URL", "http://localhost:8080"))
    parser.add_argument("--token", default=os.getenv("LOAD_TEST_TOKEN"))
    parser.add_argument("--duration", type=int, default=120, help="seconds")
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument("--unauthenticated-share", type=float, default=0.2, help="share of requests without a token")
    args = parser.parse_args()

    subject = jwt.decode(args.token, options={"verify_signature": False}).get("sub") if args.token else None
    paths = endpoints(subject)
    statuses: Counter = Counter()
    stop_at = time.monotonic() + args.duration
    print(f"{args.concurrency} workers, {args.duration} s, token: {'yes' if args.token else 'no (all 401)'}")

    async with httpx.AsyncClient(base_url=args.gateway, timeout=10) as client:
        await asyncio.gather(*(worker(client, args.token, paths, args.unauthenticated_share, stop_at, statuses)
                               for _ in range(args.concurrency)))

    total = sum(statuses.values())
    print(f"requests: {total}; by status: {dict(sorted(statuses.items(), key=str))}")


if __name__ == "__main__":
    asyncio.run(main())

"""Live canary: does the site still have the payload keys and filters the parser relies on?

    uv run python scripts/canary.py

Exits non-zero with a reason when a check fails (the weekly workflow then opens an issue).
"""

from __future__ import annotations

import asyncio

from vanmossel_mcp import server


async def check() -> None:
    res = await server.search_cars(fuel="electric", price_max=40000, types="used", postcode="2800", limit=500)
    if not res["cars"]:
        raise SystemExit("search found no electric cars: list payload or filters changed")
    if not any(c.get("distance_km") is not None for c in res["cars"]):
        raise SystemExit("no car has a branch distance: branch ids or the branch list changed")
    print(f"ok: search ({res['count']} cars, {res['pages_fetched']} pages)")

    car = await server.get_car(res["cars"][0]["id"])
    lost = [k for k in ("price_eur", "first_registration", "branch") if not car.get(k)]
    if lost:
        raise SystemExit(f"get_car lost fields: {', '.join(lost)}")
    print(f"ok: get_car {car['id']}")

    branches = await server.list_branches()
    if branches["count"] < 50:
        raise SystemExit(f"only {branches['count']} branches: the branch page changed")
    print(f"ok: branches ({branches['count']})")


def main() -> None:
    asyncio.run(check())
    print("canary passed")


if __name__ == "__main__":
    main()

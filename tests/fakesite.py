"""A fake Van Mossel site for behaviour tests.

It serves /voorraad list pages (23 cars on page 1, 24 after, like the real
site), /voorraad/<id> detail pages and /vestigingen, all as Nuxt pages with a
`__NUXT_DATA__` devalue payload, and applies the site's own filters.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from vanmossel_mcp import parse
from vanmossel_mcp.devalue import payload
from vanmossel_mcp.fetch import FetchError

FIX = Path(__file__).parent / "fixtures"
FIRST_PAGE, PAGE_SIZE = 23, 24


def encode(value: Any) -> str:
    """Serialise a value in devalue's flat-array format (the inverse of devalue.revive)."""
    arr: list[Any] = [None]

    def put(v: Any, slot: int | None = None) -> int:
        i = slot if slot is not None else len(arr)
        if slot is None:
            arr.append(None)
        if isinstance(v, dict):
            arr[i] = {k: put(x) for k, x in v.items()}
        elif isinstance(v, list):
            arr[i] = [put(x) for x in v]
        else:
            arr[i] = v
        return i

    put(value, 0)
    return json.dumps(arr)


def page(data: dict[str, Any], state: dict[str, Any] | None = None) -> str:
    body = encode({"data": data, "state": state or {}, "serverRendered": True})
    return f'<html><body><script type="application/json" id="__NUXT_DATA__" data-ssr="true">{body}</script></body></html>'


def fixture(name: str) -> str:
    return (FIX / f"{name}.html").read_text("utf-8")


def saved_list() -> dict[str, Any]:
    """Revived payload of the saved electric list page (vehicles + filters)."""
    return payload(fixture("list_electric_p2"))


def saved_vehicles() -> list[dict[str, Any]]:
    return parse.parse_list(fixture("list_electric_p2"))["cars"]


def saved_filters() -> list[dict[str, Any]]:
    pl = saved_list()
    return next(v for k, v in pl["data"].items() if k.startswith("filter-fetch-"))


def saved_detail(name: str) -> dict[str, Any]:
    pl = payload(fixture(name))
    return pl


def clone(rec: dict[str, Any], n: int, **changes: Any) -> dict[str, Any]:
    """A copy of a list vehicle with a new id and some fields changed (a__b = nested)."""
    r = copy.deepcopy(rec)
    r["id"] = f"{800000000 + n}-1"
    for path, value in changes.items():
        keys = path.split("__")
        d = r
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = value
    return r


def _fuel_key(v: dict[str, Any]) -> str:
    fuel = next((s["value"] for s in v.get("specs") or [] if s.get("type") == "fuel"), "")
    return {"elektrisch": "electric", "benzine": "petrol", "diesel": "diesel"}.get(str(fuel).lower(), "hybrid")


class FakeSite:
    def __init__(self, vehicles: list[dict[str, Any]]) -> None:
        self.vehicles = vehicles
        self.filters = saved_filters()
        self.details: dict[str, str] = {}
        self.branches_html = fixture("branches")
        self.requests: list[tuple[str, dict[str, str]]] = []
        self.ttls: dict[str, float | None] = {}
        self.fail_with: str | None = None
        self.ignore_filters = False

    # -- the site's own filtering
    def _match(self, v: dict[str, Any], p: dict[str, str]) -> bool:
        if self.ignore_filters:
            return True
        price, _, _ = parse.price_of(v.get("price"))
        km = v["condition"]["odometer"]["value_in_km"]
        checks = [
            p.get("country", "be") == v["advertiser"]["country"],
            "type" not in p or v["condition"]["formatted"]["key"] in p["type"].split(","),
            "fuel" not in p or _fuel_key(v) == p["fuel"],
        ]
        if "brand" in p:
            values = p["brand"].split(",")
            make = parse.norm(v["brand"]).replace(" ", "")
            models = [x.split("/", 1)[1] for x in values if "/" in x and x.startswith(make + "/")]
            ok = make in values and (not models or parse.norm(v["model"]).replace(" ", "") in [parse.norm(m).replace(" ", "") for m in models])
            checks.append(ok)
        if "price-buy" in p and p.get("acquisition_type"):
            lo, hi = (int(x) for x in p["price-buy"].split("-"))
            checks.append(price is not None and lo <= price <= hi)
        if "odometer" in p:
            lo, hi = (int(x) for x in p["odometer"].split("-"))
            checks.append(lo <= km <= hi)
        if "construction-year" in p:
            lo, hi = (int(x) for x in p["construction-year"].split("-"))
            checks.append(lo <= v["year"] <= hi)
        if "advertiser" in p:
            checks.append(v["advertiser"].get("_slug") in p["advertiser"].split(","))
        return all(checks)

    def _list(self, params: dict[str, str]) -> str:
        cars = [v for v in self.vehicles if self._match(v, params)]
        n = int(params.get("page", "1"))
        last = 1 if len(cars) <= FIRST_PAGE else 1 + -(-(len(cars) - FIRST_PAGE) // PAGE_SIZE)
        if n > last:
            return fixture("beyond_last_page")
        start = 0 if n == 1 else FIRST_PAGE + (n - 2) * PAGE_SIZE
        chunk = cars[start:start + (FIRST_PAGE if n == 1 else PAGE_SIZE)]
        clean = [{k: x for k, x in v.items() if not k.startswith("_")} for v in chunk]
        for v in clean:
            v["advertiser"] = {k: x for k, x in v["advertiser"].items() if not k.startswith("_")}
        return page({
            "vehicle-fetch-test": {"vehicles": clean, "amount": len(cars)},
            "filter-fetch-test": self.filters,
        })

    async def get_text(self, path: str, params: dict[str, str] | None = None, ttl: float | None = None) -> str:
        params = dict(params or {})
        self.requests.append((path, params))
        self.ttls[path] = ttl
        if self.fail_with:
            raise FetchError(self.fail_with)
        if path == parse.LIST_PATH:
            return self._list(params)
        if path == parse.BRANCHES_PATH:
            return self.branches_html
        cid = path.rsplit("/", 1)[-1]
        if cid in self.details:
            return self.details[cid]
        raise FetchError(f"not found: {path}")

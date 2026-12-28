import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from tests.fakesite import FakeSite, page, saved_vehicles
from vanmossel_mcp import parse, server


def test_fuel_and_types():
    assert server._fuel(None) is None and server._fuel(" Elektrisch ") == "electric"
    assert server._types(None) == ["used", "demo"]
    assert server._types("all") == ["used", "demo", "new"] and server._types(" , ") == ["used", "demo", "new"]
    assert server._types(["occasion", "used", "nieuw"]) == ["used", "new"]


@pytest.mark.parametrize(
    "query,name,ok",
    [
        ("ID3", "ID.3", True), ("id.3", "ID.3 Neo", True), ("ID 3", "ID.3", True), ("MG4", "MG4 EV", True),
        ("Mokka e", "Mokka-e", True), ("Enyaq", "Enyaq iV", True), ("EV3", "EV6", False), ("ID.4", "ID.3", False),
        ("X", "", False),
    ],
)
def test_model_matches(query, name, ok):
    assert server.model_matches(query, name) is ok


OPTIONS = [
    {"value": "volkswagen", "label": "Volkswagen", "parent": None},
    {"value": "volkswagen/id.3", "label": "Volkswagen ID.3", "parent": "volkswagen"},
    {"value": "volkswagen/id.3neo", "label": "Volkswagen ID.3 Neo", "parent": "volkswagen"},
    {"value": "cupra", "label": "CUPRA", "parent": None},
    {"value": "cupra/born", "label": "Born", "parent": "cupra"},
    {"value": "mercedes-benz", "label": "Mercedes-Benz", "parent": None},
]


def test_resolve_brand_values():
    assert server.resolve_brand_values(OPTIONS, "VW", None) == ["volkswagen"]
    assert server.resolve_brand_values(OPTIONS, "mercedes", None) == ["mercedes-benz"]
    assert server.resolve_brand_values(OPTIONS, "Volkswagen", "ID.3") == ["volkswagen", "volkswagen/id.3", "volkswagen/id.3neo"]
    assert server.resolve_brand_values(OPTIONS, None, "Born") == ["cupra", "cupra/born"]
    assert server.resolve_brand_values(OPTIONS, "Cupra", "ID.3") == []
    assert server.resolve_brand_values(OPTIONS, "Trabant", "601") == []


def test_branch_coordinates_fallback():
    assert server._coords(None) is None
    assert server._coords({"lat": None, "lon": None, "postcode": None}) is None
    assert server._coords({"lat": None, "lon": None, "postcode": "2500"})
    assert server._coords({"lat": None, "lon": None, "postcode": "0000"}) is None


@pytest.fixture
def site(monkeypatch):
    s = FakeSite(saved_vehicles())
    monkeypatch.setattr(server, "fetcher", s)
    return s


def test_branch_page_errors_become_tool_errors(site):
    site.branches_html = page({"x": {}})
    with pytest.raises(ToolError, match="no branch list"):
        asyncio.run(server.list_branches())


def test_radius_requires_postcode_for_branches(site):
    with pytest.raises(ToolError, match="requires postcode"):
        asyncio.run(server.list_branches(radius_km=5))


def test_model_filter_is_checked_locally(site):
    site.ignore_filters = True
    r = asyncio.run(server.search_cars(brand="Opel", model="Corsa", types="all"))
    assert r["cars"] and all(c["model"] == "Corsa-e" for c in r["cars"])


def test_brand_filter_is_checked_locally(site):
    site.ignore_filters = True
    r = asyncio.run(server.search_cars(brand="MG", types="all"))
    assert r["cars"] and all(c["brand"] == "MG" for c in r["cars"])


def test_price_bounds_are_checked_locally(site):
    site.ignore_filters = True
    lo = asyncio.run(server.search_cars(price_min=21000, types="all"))
    assert lo["cars"] and all(c["price_eur"] >= 21000 for c in lo["cars"])
    hi = asyncio.run(server.search_cars(price_max=20000, types="all"))
    assert hi["cars"] and all(c["price_eur"] <= 20000 for c in hi["cars"])


def test_year_and_km_are_checked_locally(site):
    site.ignore_filters = True
    site.vehicles[1]["year"] = None
    site.vehicles[2]["condition"]["odometer"]["value_in_km"] = None
    r = asyncio.run(server.search_cars(year_min=2023, km_max=50000, types="all"))
    ids = {c["id"] for c in r["cars"]}
    assert r["cars"] and site.vehicles[1]["id"] not in ids and site.vehicles[2]["id"] not in ids
    r = asyncio.run(server.search_cars(year_max=2025, types="all"))
    assert all(c["year"] <= 2025 for c in r["cars"])


def test_get_car_parse_error(site):
    site.details["1234567-1"] = "<html>no payload</html>"
    with pytest.raises(ToolError, match="1234567-1: page has no __NUXT_DATA__"):
        asyncio.run(server.get_car("1234567"))


def test_main_runs_the_server(monkeypatch):
    ran = []
    monkeypatch.setattr(server.server, "run", lambda: ran.append(1))
    server.main()
    assert ran == [1]


def test_parse_helpers_used_by_the_server():
    assert parse.LIST_PATH == "/voorraad" and parse.BRANCHES_PATH == "/vestigingen"


def test_branch_list_is_cached_for_a_day(site):
    asyncio.run(server.list_branches())
    assert site.ttls[parse.BRANCHES_PATH] == server.BRANCHES_TTL_S == 86400


@pytest.mark.parametrize("query,name", [("3", "308"), ("3", "3008"), ("ID", "IDx"), ("e-2", "e-208")])
def test_model_tokens_must_match_whole(query, name):
    assert server.model_matches(query, name) is False


def test_local_model_check_ignores_the_version_text(site):
    site.ignore_filters = True
    site.vehicles[0].update(brand="Volkswagen", model="ID.4", type="Pro 77 kWh 3 jaar garantie")
    r = asyncio.run(server.search_cars(brand="Volkswagen", model="ID.3", types="all"))
    assert all(c["model"] != "ID.4" for c in r["cars"])

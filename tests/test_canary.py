"""The weekly live canary checks the payload keys and filters the parser relies on (#10)."""

import asyncio
import importlib.util
import runpy
from pathlib import Path

import pytest

from tests.fakesite import FakeSite, fixture, saved_vehicles
from vanmossel_mcp import server

PATH = Path(__file__).parents[1] / "scripts" / "canary.py"
spec = importlib.util.spec_from_file_location("canary", PATH)
canary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(canary)


@pytest.fixture
def site(monkeypatch):
    s = FakeSite(saved_vehicles())
    for v in s.vehicles:
        s.details[v["id"]] = fixture("detail_id3_hasselt").replace("217796491-1", v["id"])
    monkeypatch.setattr(server, "fetcher", s)
    return s


def test_passes_on_a_healthy_site(site, capsys):
    asyncio.run(canary.check())
    out = capsys.readouterr().out
    assert "ok: search" in out and "ok: get_car" in out and "ok: branches" in out


def test_fails_when_the_search_finds_nothing(site):
    site.vehicles = []
    with pytest.raises(SystemExit, match="search found no electric cars"):
        asyncio.run(canary.check())


def test_fails_when_cars_have_no_distance(site):
    for v in site.vehicles:
        v["advertiser"]["id"] = "VMV9999"
    with pytest.raises(SystemExit, match="no car has a branch distance"):
        asyncio.run(canary.check())


def test_fails_when_details_lose_their_fields(site, monkeypatch):
    async def bare(car):
        return {"id": car, "price_eur": None, "branch": None, "battery": {}, "first_registration": None}

    monkeypatch.setattr(server, "get_car", bare)
    with pytest.raises(SystemExit, match="get_car lost fields: price_eur, first_registration, branch"):
        asyncio.run(canary.check())


def test_fails_when_few_branches_are_left(site, monkeypatch):
    async def few(**kw):
        return {"count": 3, "branches": []}

    monkeypatch.setattr(server, "list_branches", few)
    with pytest.raises(SystemExit, match="only 3 branches"):
        asyncio.run(canary.check())


def test_runs_as_a_script(site, monkeypatch, capsys):
    runpy.run_path(str(PATH), run_name="__main__")
    assert "canary passed" in capsys.readouterr().out

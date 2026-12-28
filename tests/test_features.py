"""Step definitions for the behaviour scenarios in tests/features."""

import asyncio
import re

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from pytest_bdd import given, parsers, scenarios, then, when

from tests.fakesite import FakeSite, clone, fixture, page, saved_vehicles
from vanmossel_mcp import parse, server

scenarios("features")


@pytest.fixture
def ctx():
    return {}


def _slugs():
    return {b["id"]: b["slug"] for b in parse.parse_branches(fixture("branches")).values()}


@pytest.fixture
def site(monkeypatch):
    cars = saved_vehicles()
    slugs = _slugs()
    for c in cars:
        c["advertiser"]["_slug"] = slugs.get(c["advertiser"]["id"])
    s = FakeSite(cars)
    monkeypatch.setattr(server, "fetcher", s)
    return s


@given("the Van Mossel site has the saved electric stock")
def stock(site):
    return site


@given("the Van Mossel site has the saved detail pages")
def details(site):
    for name, cid in [
        ("detail_id3_hasselt", "217796491-1"),
        ("detail_e2008_lokeren", "12967007-1"),
        ("detail_courier_demo", "413594954-1"),
        ("detail_spring_new", "16244894-1"),
    ]:
        site.details[cid] = fixture(name)


@given(parsers.parse("the stock is copied to {n:d} cars"))
def copied(site, n):
    base = site.vehicles
    site.vehicles = [clone(base[i % len(base)], i) for i in range(n)]


@given(parsers.parse("car {i:d} repeats car {j:d}"))
def repeats(site, i, j):
    site.vehicles[i - 1] = site.vehicles[j - 1]


@given(parsers.parse("the page limit is {n:d}"))
def page_limit(monkeypatch, n):
    monkeypatch.setattr(server, "MAX_PAGES", n)


@given("the site repeats page 1 forever")
def repeat_page(site):
    real = site._list

    def same(params):
        return real({k: v for k, v in params.items() if k != "page"})

    site._list = same


@given("the site ignores its filters")
def ignores(site):
    site.ignore_filters = True


@given(parsers.parse("car {i:d} has no price"))
def no_price(site, i):
    site.vehicles[i - 1]["price"]["purchase"] = {"formatted": "op aanvraag"}


@given(parsers.parse("car {i:d} costs {price:d} euro excluding VAT"))
def excl_vat(site, i, price):
    site.vehicles[i - 1]["price"]["purchase"] = {"formatted": f"€ {price}", "suffix": "Excl. BTW"}


@then(parsers.parse("car {i:d} costs {price:d} euro including VAT"))
def incl_vat(ctx, site, i, price):
    car = next(c for c in _cars(ctx) if c["id"] == site.vehicles[i - 1]["id"])
    assert car["price_incl_vat_eur"] == price and car["price_excl_vat"] is True


@given(parsers.parse("car {i:d} is a petrol car"))
def petrol(site, i):
    for s in site.vehicles[i - 1]["specs"]:
        if s["type"] == "fuel":
            s["value"] = "Benzine"


@given(parsers.parse("car {i:d} is sold by an unknown branch"))
def unknown_branch(site, i):
    site.vehicles[i - 1]["advertiser"]["id"] = "VMV9999"


def _edit_branch(site, bid, **changes):
    pl = parse._load(site.branches_html)
    for v in pl["data"].values():
        for loc in parse._g(v, "data") or []:
            if isinstance(loc, dict) and loc.get("id") == bid:
                for k, x in changes.items():
                    if k == "postalCode":
                        loc["address"]["postalCode"] = x
                    else:
                        loc[k] = x
    site.branches_html = page(pl["data"])


@given(parsers.parse('the branch "{bid}" has no coordinates'))
def no_coords(site, bid):
    _edit_branch(site, bid, coordinates={"lat": None, "lng": None})


@given(parsers.parse('the branch "{bid}" has no coordinates and no postcode'))
def no_coords_pc(site, bid):
    _edit_branch(site, bid, coordinates={"lat": None, "lng": None}, postalCode=None)


@given(parsers.parse('the site answers "{message}"'))
def site_fails(site, message):
    site.fail_with = message


@given("the site sends pages without a stock list")
def no_list(site):
    site._list = lambda params: page({"something-else": {}})


@given(parsers.parse('the page of "{cid}" shows car "{other}"'))
def other_car(site, cid, other):
    site.details[cid] = fixture("detail_id3_hasselt")


@given(parsers.re(r'the page of "(?P<cid>[^"]+)" is the ID.3 page with (?P<change>.+)'))
def id3_variant(site, cid, change):
    pl = parse._load(fixture("detail_id3_hasselt"))
    key = next(k for k in pl["data"] if k.startswith("vehicle-detail-"))
    rec = pl["data"][key]
    rec["id"] = cid
    if m := re.fullmatch(r'"(.+)" in the title', change):
        rec["description"]["title"] += f" | {m.group(1)}"
    elif change == "no battery health item":
        for sec in rec["information"]:
            for sub in sec["subsections"]:
                sub["items"] = [it for it in sub["items"] if not it["key"].endswith("battery.condition")]
    elif change == "the deleted flag set":
        rec["deleted"] = True
    else:
        value = re.fullmatch(r'availability "(.+)"', change).group(1)
        rec["structuredData"]["schema"]["offers"]["availability"] = {"@value": f"https://schema.org/{value}"}
    site.details[cid] = page(pl["data"])


@given(parsers.parse('car {i:d} has "{word}" in its version'))
def version_word(site, i, word):
    site.vehicles[i - 1]["type"] += f" {word}"


@given(parsers.parse('the page of "{cid}" has no car'))
def no_car(site, cid):
    site.details[cid] = page({"nothing": {}})


# ---------------------------------------------------------------- search_cars

ARGS = {
    'fuel "electric", postcode "2590" and radius 50 km': dict(fuel="electric", postcode="2590", radius_km=50),
    'types "new"': dict(types="new"),
    'types "all"': dict(types="all"),
    'types "vintage"': dict(types="vintage"),
    'brand "Opel" and model "Mokka e"': dict(brand="Opel", model="Mokka e", types="all"),
    'brand "MG"': dict(brand="MG", types="all"),
    'model "500e"': dict(model="500e", types="all"),
    'brand "Trabant"': dict(brand="Trabant"),
    "price 19000 to 20000 euro, at most 50000 km and year 2023 to 2023": dict(
        price_min=19000, price_max=20000, km_max=50000, year_min=2023, year_max=2023, types="all"
    ),
    'postcode "2590"': dict(postcode="2590", types="all"),
    'postcode "8670" and radius 2 km': dict(postcode="8670", radius_km=2),
    'fuel "electric", postcode "2590", radius 50 km and only available cars': dict(
        fuel="electric", postcode="2590", radius_km=50, available_only=True
    ),
    "radius 10 km only": dict(radius_km=10),
    'postcode "0000"': dict(postcode="0000"),
    'fuel "steam"': dict(fuel="steam"),
}


def _run(ctx, coro, expect_error):
    try:
        ctx["result"] = asyncio.run(coro)
    except ToolError as e:
        if not expect_error:
            raise
        ctx["error"] = str(e)


@when(parsers.parse("I search with {args} expecting an error"))
def search_error(ctx, args):
    _run(ctx, server.search_cars(limit=500, **ARGS[args]), True)
    assert "error" in ctx


@when(parsers.re(r"I search with (?P<args>(?!.*expecting an error).+)"))
def search(ctx, args):
    _run(ctx, server.search_cars(limit=500, **ARGS[args]), False)


def _cars(ctx):
    return ctx["result"]["cars"]


@then(parsers.parse('the results contain "{cid}" at "{branch}" for {price:d} euro'))
def contains(ctx, cid, branch, price):
    car = next(c for c in _cars(ctx) if c["id"] == cid)
    assert car["branch"]["name"] == branch and car["price_eur"] == price


@then(parsers.parse("every car is within {km:d} km, nearest first"))
def within(ctx, km):
    d = [c["distance_km"] for c in _cars(ctx)]
    assert d and all(x <= km for x in d) and d == sorted(d)
    assert ctx["result"]["origin"]["postcode"] == "2590"


@then(parsers.parse('no result is a "{cat}" car'))
def none_of(ctx, cat):
    assert all(c["category"] != cat for c in _cars(ctx))


@then(parsers.parse('every result is a "{cat}" car'))
def all_of(ctx, cat):
    assert _cars(ctx) and all(c["category"] == cat for c in _cars(ctx))


@then(parsers.parse('the results include "{a}" and "{b}" cars'))
def include(ctx, a, b):
    cats = {c["category"] for c in _cars(ctx)}
    assert {a, b} <= cats


@then(parsers.parse('every result is an "{brand}" "{model}"'))
@then(parsers.parse('every result is a "{brand}" "{model}"'))
def brand_model(ctx, brand, model):
    assert _cars(ctx) and all(c["brand"] == brand and c["model"] == model for c in _cars(ctx))


@then(parsers.parse('every result is an "{brand}" car'))
def brand_only(ctx, brand):
    assert _cars(ctx) and all(c["brand"] == brand for c in _cars(ctx))


@then(parsers.parse('the site was asked for fuel "{fuel}" and type "{types}"'))
def asked_fuel(site, fuel, types):
    params = site.requests[-1][1]
    assert params["fuel"] == fuel and params["type"] == types and params["country"] == "be"


@then(parsers.parse('the site was asked for brand "{brand}"'))
def asked_brand(site, brand):
    assert site.requests[-1][1]["brand"] == brand


@then(parsers.parse('the site was asked for price "{price}", odometer "{km}" and year "{year}"'))
def asked_ranges(site, price, km, year):
    p = site.requests[-1][1]
    assert p["price-buy"] == price and p["odometer"] == km and p["construction-year"] == year
    assert p["acquisition_type"] == server.PURCHASE


@then("the site was not asked to filter by branch")
def no_branch_filter(site):
    # The stock's advertiser slugs differ from the /vestigingen slugs, so a
    # branch filter silently drops cars (see issue #4): always filter locally.
    assert all("advertiser" not in params for _, params in site.requests)


@then("there are no results and a note says no branch is that close")
def no_branch(ctx):
    assert ctx["result"]["count"] == 0 and "no Van Mossel branch" in ctx["result"]["note"]


@then("the site was not asked for the stock")
def not_asked(site):
    assert all(path != parse.LIST_PATH for path, _ in site.requests)


@then("there are no results and a note explains why")
def no_results(ctx):
    assert ctx["result"]["count"] == 0 and "Trabant" in ctx["result"]["note"]


@then(parsers.parse("every car costs {lo:d} to {hi:d} euro, has at most {km:d} km and is from {year:d}"))
def ranges(ctx, lo, hi, km, year):
    cars = _cars(ctx)
    assert cars and all(lo <= c["price_eur"] <= hi and c["km"] <= km and c["year"] == year for c in cars)


@then(parsers.parse("the results do not contain car {i:d}"))
def not_contains(ctx, site, i):
    cid = site.vehicles[i - 1]["id"]
    assert all(c["id"] != cid for c in _cars(ctx))


@then(parsers.parse("{n:d} cars are found over {p:d} pages"))
def found(ctx, n, p):
    assert ctx["result"]["count"] == n and ctx["result"]["pages_fetched"] == p


@then(parsers.parse("the result says {n:d} of {total:d} cars were found"))
def incomplete(ctx, n, total):
    assert f"{n} of the {total}" in ctx["result"]["incomplete"]


@then("the result is not marked incomplete")
def complete(ctx):
    assert "incomplete" not in ctx["result"]


@then(parsers.parse("the result says it was truncated after {p:d} pages"))
def truncated(ctx, p):
    assert f"after {p} pages" in ctx["result"]["truncated"] and ctx["result"]["pages_fetched"] == p


@then(parsers.parse("the results are sorted by price with car {i:d} last"))
def sorted_price(ctx, site, i):
    cars = _cars(ctx)
    prices = [c["price_eur"] for c in cars[:-1]]
    assert prices == sorted(prices) and cars[-1]["id"] == site.vehicles[i - 1]["id"]


@then(parsers.parse("car {i:d} has no distance and is listed last"))
def no_distance(ctx, site, i):
    last = _cars(ctx)[-1]
    assert last["id"] == site.vehicles[i - 1]["id"] and last["distance_km"] is None


@then(parsers.parse('the error mentions "{text}"'))
def error_mentions(ctx, text):
    assert text in ctx["error"]


# ---------------------------------------------------------------- get_car


@when(parsers.parse('I get car "{car}" expecting an error'))
def get_error(ctx, car):
    _run(ctx, server.get_car(car), True)
    assert "error" in ctx


@when(parsers.re(r'I get car "(?P<car>[^"]+)"$'))
def get(ctx, car):
    _run(ctx, server.get_car(car), False)


@then(parsers.parse('the car is a "{cat}" "{brand}" "{model}" for {price:d} euro'))
def car_is(ctx, cat, brand, model, price):
    r = ctx["result"]
    assert (r["category"], r["brand"], r["model"], r["price_eur"]) == (cat, brand, model, price)


@then(parsers.parse('the first registration is "{date}"'))
def first_reg(ctx, date):
    assert ctx["result"]["first_registration"] == date


@then(parsers.parse("the battery has {kwh:d} kWh and a state of health of {soh:d} %"))
def battery(ctx, kwh, soh):
    b = ctx["result"]["battery"]
    assert b["capacity_kwh"] == kwh and b["soh_pct"] == soh


@then(parsers.parse('the warranty is {months:d} months from "{source}"'))
def warranty(ctx, months, source):
    w = ctx["result"]["warranty"]
    assert w["months"] == months and source in w["source"]


@then(parsers.parse('the warranty source mentions "{text}"'))
def warranty_source(ctx, text):
    assert text in ctx["result"]["warranty"]["source"]


@then(parsers.parse('car {i:d} has availability "{status}" with evidence "{evidence}"'))
def car_avail(ctx, site, i, status, evidence):
    car = next(c for c in _cars(ctx) if c["id"] == site.vehicles[i - 1]["id"])
    assert car["availability"] == {"status": status, "evidence": evidence}


@then(parsers.parse("car {i:d} has no availability hint"))
def car_no_avail(ctx, site, i):
    car = next(c for c in _cars(ctx) if c["id"] == site.vehicles[i - 1]["id"])
    assert car["availability"] is None


@then(parsers.parse('the availability is "{status}" with evidence "{evidence}"'))
def avail_evidence(ctx, status, evidence):
    assert ctx["result"]["availability"] == {"status": status, "evidence": evidence}


@then(parsers.re(r'the availability is "(?P<status>[^"]+)"$'))
def avail(ctx, status):
    assert ctx["result"]["availability"]["status"] == status


@then(parsers.parse('the branch is "{name}" in "{pc}" with coordinates'))
def branch(ctx, name, pc):
    b = ctx["result"]["branch"]
    assert b["name"] == name and b["postcode"] == pc and b["lat"] and b["lon"]


@then(parsers.parse('the branch phone is "{phone}"'))
def phone(ctx, phone):
    assert ctx["result"]["branch"]["phone"] == phone


@then(parsers.parse('{flag} is true with evidence containing "{text}"'))
def flag_true(ctx, flag, text):
    assert ctx["result"][flag] is True and text in ctx["result"][f"{flag}_evidence"].lower()


@then(parsers.parse("{flag} is not mentioned"))
def flag_none(ctx, flag):
    assert ctx["result"][flag] is None and ctx["result"][f"{flag}_evidence"] is None


@then(parsers.parse("the price including VAT is {price:d} euro"))
def detail_incl(ctx, price):
    assert ctx["result"]["price_incl_vat_eur"] == price


@then(parsers.parse('the battery health is {pct:g} % from "{source}"'))
def soh_source(ctx, pct, source):
    b = ctx["result"]["battery"]
    assert b["soh_pct"] == pct and b["soh_source"] == source


@then(parsers.parse("car {i:d} has a battery health of {pct:g} %"))
def car_soh(ctx, site, i, pct):
    car = next(c for c in _cars(ctx) if c["id"] == site.vehicles[i - 1]["id"])
    assert car["battery_soh_pct"] == pct


@then("the price is excluding VAT")
def excl(ctx):
    assert ctx["result"]["price_excl_vat"] is True


# ---------------------------------------------------------------- list_branches


@when(parsers.parse('I list branches within {km:d} km of "{pc}"'))
def branches_near(ctx, km, pc):
    _run(ctx, server.list_branches(postcode=pc, radius_km=km), False)


@when(parsers.parse('I list branches named "{name}"'))
def branches_named(ctx, name):
    _run(ctx, server.list_branches(name=name), False)


@when("I list all branches")
def branches_all(ctx):
    _run(ctx, server.list_branches(), False)


@when(parsers.parse('I list branches near "{pc}"'))
def branches_pc(ctx, pc):
    _run(ctx, server.list_branches(postcode=pc), False)


@then(parsers.parse("every branch is within {km:d} km, nearest first"))
def b_within(ctx, km):
    d = [b["distance_km"] for b in ctx["result"]["branches"]]
    assert d and all(x <= km for x in d) and d == sorted(d)


@then(parsers.parse('every branch name contains "{text}"'))
def b_named(ctx, text):
    bs = ctx["result"]["branches"]
    assert bs and all(text in b["name"] for b in bs)


@then(parsers.parse("there are more than {n:d} branches sorted by name"))
def b_many(ctx, n):
    names = [b["name"] for b in ctx["result"]["branches"]]
    assert len(names) > n and names == sorted(names)


@then(parsers.parse('branch "{bid}" has no distance and is listed last'))
def b_last(ctx, bid):
    last = ctx["result"]["branches"][-1]
    assert last["id"] == bid and last["distance_km"] is None

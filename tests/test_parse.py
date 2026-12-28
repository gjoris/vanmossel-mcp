import pytest

from tests.fakesite import fixture, page
from vanmossel_mcp import parse
from vanmossel_mcp.parse import ParseError


def test_path_helper():
    d = {"a": [{"b": 1}]}
    assert parse._g(d, "a", 0, "b") == 1
    assert parse._g(d, "a", 5) is None
    assert parse._g(d, "a", "b") is None
    assert parse._g(d, "x", 0) is None


@pytest.mark.parametrize("v,s", [(None, None), (True, None), (3, "3"), (" a  b ", "a b"), ("  ", None), ([1], None)])
def test_text(v, s):
    assert parse._s(v) == s


@pytest.mark.parametrize("v,n", [(None, None), (False, None), (7, 7), (7.9, 7), ("€ 21.895", 21895), ("88,71%", 88), ("x", None), ({}, None)])
def test_int(v, n):
    assert parse._int(v) == n


@pytest.mark.parametrize("v,n", [(None, None), (True, None), (2, 2.0), ("7,4 kW", 7.4), ("none", None), ([], None)])
def test_num(v, n):
    assert parse._num(v) == n


def test_norm_and_strip_html():
    assert parse.norm("Scénic E-Tech") == "scenic e tech"
    assert parse.strip_html("<p>12&nbsp;maanden <b>garantie</b></p>") == "12 maanden garantie"


def test_list_page():
    lst = parse.parse_list(fixture("list_electric_p2"))
    assert lst["total"] == 718 and len(lst["cars"]) == 24
    vw = [o for o in lst["brand_options"] if o["value"].startswith("volkswagen")]
    assert {"value": "volkswagen/id.3", "label": "Volkswagen ID.3", "parent": "volkswagen"}.items() <= next(
        o for o in vw if o["value"] == "volkswagen/id.3"
    ).items()


def test_list_page_without_amount_or_filters():
    lst = parse.parse_list(page({"vehicle-fetch-x": {"vehicles": [{"id": "1-1"}, {"no": "id"}, "junk"]}, "filter-fetch-x": "junk"}))
    assert lst["total"] == 1 and lst["brand_options"] == []


def test_brand_options_skip_bad_entries():
    filters = ["junk", {"internalFilterKey": "fuel"}, {"internalFilterKey": "brand", "options": [{"value": "x"}, {"value": "a", "display_value": "A"}]}]
    assert parse.brand_options(filters) == [{"value": "a", "label": "A", "parent": None, "amount": None}]


@pytest.mark.parametrize(
    "html,match",
    [
        ("<html></html>", "no __NUXT_DATA__"),
        (page({"vehicle-fetch-x": {"vehicles": "none"}}), "no vehicle list"),
    ],
)
def test_list_errors(html, match):
    with pytest.raises(ParseError, match=match):
        parse.parse_list(html)


def test_payload_without_data_dict():
    with pytest.raises(ParseError, match="no vehicle list"):
        parse.parse_list(page("not a dict"))


@pytest.mark.parametrize(
    "price,expected",
    [
        ({"purchase": {"formatted": "€ 21.895"}}, (21895, "€ 21.895", False)),
        ({"purchase": {"formatted": "op aanvraag"}}, (None, "op aanvraag", False)),
        ({"purchase": {"amount": 100, "formatted": "€ 100", "suffix": "Excl. BTW"}}, (100, "€ 100", True)),
        ({"purchase": None}, (None, None, False)),
        (None, (None, None, False)),
    ],
)
def test_price(price, expected):
    assert parse.price_of(price) == expected


def test_summarize_with_and_without_branches():
    rec = parse.parse_list(fixture("list_electric_p2"))["cars"][1]
    branches = parse.parse_branches(fixture("branches"))
    c = parse.summarize(rec, branches)
    assert c["id"] == "101309670-1" and c["url"].startswith("https://www.vanmossel.be/voorraad/101309670-1-")
    assert c["branch"]["city"] == "Hasselt" and c["category"] == "used" and c["fuel"] == "Elektrisch"
    bare = parse.summarize({"id": "5-1", "advertiser": "junk"})
    assert bare["url"] == "https://www.vanmossel.be/voorraad/5-1" and bare["branch"]["city"] is None


def test_branches():
    b = parse.parse_branches(fixture("branches"))
    assert len(b) > 100
    lier = b["VMV0159"]
    assert lier["name"] == "Van Mossel Opel Lier" and lier["postcode"] == "2500" and lier["lat"] and lier["phone"]


def test_branch_postcode_and_hours_are_normalised():
    loc = {
        "id": "X1", "coordinates": {"lat": 1, "lng": 2}, "address": {"postalCode": "B-2140", "country": "be"},
        "tags": "junk", "openingHours": ["junk", {"monday": "9-18"}],
    }
    b = parse._branch(loc)
    assert b["postcode"] == "2140" and b["country"] == "BE" and b["opening_hours"]["monday"] == "9-18"
    assert parse._branch({**loc, "address": {"postalCode": "Luxembourg"}})["postcode"] == "Luxembourg"
    assert parse._branch({"coordinates": {}}) is None


def test_branch_page_without_branches():
    with pytest.raises(ParseError, match="no branch list"):
        parse.parse_branches(page({"x": {"data": [{"coordinates": {}, "id": None}]}}))


def test_detail_id3():
    rec, branch = parse.parse_detail(fixture("detail_id3_hasselt"))
    d = parse.detail(rec, branch)
    assert d["first_registration"] == "2021-09-03" and d["battery"]["soh_pct"] == 88
    assert d["vin"] and d["car_pass_url"].startswith("https://public.car-pass.be/")
    assert d["warranty"]["months"] == 12 and d["branch"]["email"] == "ucc.hasselt@vanmossel.be"
    assert d["owners"] == 1 and d["equipment"]


def test_detail_without_branch_uses_the_seller():
    rec, _ = parse.parse_detail(fixture("detail_id3_hasselt"))
    d = parse.detail(rec, None)
    assert d["branch"]["name"] == "Van Mossel Used Cars Center Hasselt" and d["branch"]["postcode"] == "3500"
    assert d["branch"]["lat"] is None and d["branch"]["phone"].startswith("+32")


def test_detail_minimal_record():
    d = parse.detail({"id": "1-1", "brand": "X", "model": "Y", "information": [{"key": "k", "subsections": [{"items": [{"no": "key"}], "features": [None], "htmlContent": "<p>Info</p>"}]}]}, None)
    assert d["title"] == "X Y" and d["branch"] is None and d["availability"] == {"status": "unknown", "evidence": None}
    assert d["warranty"] == {"months": None, "items": [], "source": None}


def test_detail_errors():
    with pytest.raises(ParseError, match="no vehicle details"):
        parse.parse_detail(page({"vehicle-detail-x": {"no": "id"}}))


def test_warranty_from_delivery_package():
    rec = {"category": "used", "delivery_packages": [{"name": "Niets"}, {"name": "Standaard", "description": {"html": "<li>12 maanden Van Mossel garantie*</li>"}}]}
    w = parse.warranty(rec, {}, "used")
    assert w["months"] == 12 and "delivery package" in w["source"]


def test_warranty_without_months():
    items = {"w": {"section": "warranty", "label": "Garantie", "value": None, "display": "ja"}}
    assert parse.warranty({}, items, "used")["months"] is None


@pytest.mark.parametrize(
    "rec,title,status",
    [
        ({"deleted": True}, "", "sold"),
        ({}, "ID.3 | VERKOCHT", "sold"),
        ({}, "ID.3 gereserveerd", "reserved"),
        ({}, "Frontera verwacht", "expected"),
        ({"structuredData": {"schema": {"offers": {"availability": "https://schema.org/SoldOut"}}}}, "", "sold"),
        ({"structuredData": {"schema": {"offers": {"availability": {"@value": "https://schema.org/PreOrder"}}}}}, "", "expected"),
        ({"structuredData": {"schema": {"offers": {"availability": "https://schema.org/Weird"}}}}, "", "unknown"),
    ],
)
def test_availability(rec, title, status):
    assert parse.availability(rec, title)["status"] == status


def test_detail_ignores_branches_of_other_advertisers():
    pl = parse._load(fixture("detail_id3_hasselt"))
    rec = next(v for k, v in pl["data"].items() if k.startswith("vehicle-detail-"))
    html = page({"vehicle-detail-x": rec, "locs": {"data": [{"id": "VMV0001", "coordinates": {"lat": 1, "lng": 2}}]}})
    _, branch = parse.parse_detail(html)
    assert branch is None


def test_page_past_the_last_one_is_an_empty_list():
    lst = parse.parse_list(fixture("beyond_last_page"))
    assert lst == {"total": 0, "cars": [], "brand_options": [], "past_end": True}


@pytest.mark.parametrize(
    "text,hit",
    [("SOH 94,4%", (94.4, "SOH 94,4%")), ("soh: 97 %", (97.0, "soh: 97 %")), ("SOH 12%", None), ("SOHO 95%", None), (None, None)],
)
def test_soh_from_text(text, hit):
    assert parse.soh_from_text(text) == hit

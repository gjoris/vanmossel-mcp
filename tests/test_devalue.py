import json

import pytest

from tests.fakesite import encode, fixture, page
from vanmossel_mcp import devalue
from vanmossel_mcp.devalue import PayloadError


def html(arr):
    return f'<script type="application/json" id="__NUXT_DATA__">{json.dumps(arr)}</script>'


def test_round_trip_of_the_test_encoder():
    value = {"a": [1, "x", None, True, {"b": 2.5}], "c": {}}
    assert devalue.revive(json.loads(encode(value))) == value


def test_real_pages_decode():
    for name in ("list_electric_p2", "branches", "detail_id3_hasselt"):
        assert "data" in devalue.payload(fixture(name))


def test_wrappers_and_special_types():
    arr = [
        {"r": 1, "d": 3, "s": 4, "m": 5, "n": 6, "u": -1, "nan": -3, "z": -6, "x": 7, "big": 8, "empty": 9},
        ["Reactive", 2],
        "inner",
        ["Date", "2026-12-28T00:00:00Z"],
        ["Set", 2, 2],
        ["Map", 2, 2],
        ["null", "k", 2],
        ["Mystery", 2],
        ["BigInt", "12"],
        ["EmptyRef"],
    ]
    out = devalue.revive(arr)
    assert out == {
        "r": "inner", "d": "2026-12-28T00:00:00Z", "s": ["inner", "inner"], "m": {"inner": "inner"},
        "n": {"k": "inner"}, "u": None, "nan": None, "z": 0, "x": "inner", "big": "12", "empty": None,
    }


def test_shared_and_cyclic_references():
    arr = [{"a": 1, "b": 1}, {"self": 0}]
    out = devalue.revive(arr)
    assert out["a"] is out["b"] and out["a"]["self"] is out
    lst = devalue.revive([[0]])
    assert lst[0] is lst
    wrapped = devalue.revive([["Reactive", 0]])
    assert wrapped is None


def test_typed_entries_without_argument():
    assert devalue.revive([["Date"]]) is None
    assert devalue.revive([["Mystery"]]) is None


@pytest.mark.parametrize(
    "doc,match",
    [
        ("<html></html>", "no __NUXT_DATA__"),
        ('<script id="__NUXT_DATA__">{not json</script>', "not valid JSON"),
        ('<script id="__NUXT_DATA__">[]</script>', "not a devalue array"),
        ('<script id="__NUXT_DATA__">{"a": 1}</script>', "not a devalue array"),
    ],
)
def test_extract_errors(doc, match):
    with pytest.raises(PayloadError, match=match):
        devalue.extract(doc)


@pytest.mark.parametrize(
    "arr,match",
    [([{"a": "x"}], "bad reference"), ([{"a": True}], "bad reference"), ([{"a": 5}], "out of range")],
)
def test_bad_references(arr, match):
    with pytest.raises(PayloadError, match=match):
        devalue.revive(arr)


def test_too_deep(monkeypatch):
    monkeypatch.setattr(devalue, "MAX_DEPTH", 3)
    arr = [{"a": 1}, {"a": 2}, {"a": 3}, {"a": 4}, {"a": 5}, "end"]
    with pytest.raises(PayloadError, match="too deeply"):
        devalue.revive(arr)


def test_payload_root_must_be_an_object():
    with pytest.raises(PayloadError, match="root is not an object"):
        devalue.payload(html(["just a string"]))


def test_test_page_helper_is_decodable():
    assert devalue.payload(page({"k": {"v": 1}}))["data"] == {"k": {"v": 1}}


def test_nested_maps_with_shared_keys_decode_quickly():
    import time

    arr = [["Map", i + 1, i + 1] for i in range(60)] + ["leaf"]
    t = time.monotonic()
    out = devalue.revive(arr)
    assert time.monotonic() - t < 1
    assert list(out) == ["#1"]


def test_map_keys_keep_primitive_values():
    assert devalue.revive([["Map", 1, 2, 3, 2], "k", "v", 7]) == {"k": "v", "7": "v"}


@pytest.mark.parametrize("tag", ["Set", "Reactive", "Map"])
def test_deep_nesting_is_a_payload_error_not_a_crash(tag):
    arr = [[tag, i + 1] + ([i + 1] if tag == "Map" else []) for i in range(5000)] + ["leaf"]
    with pytest.raises(PayloadError, match="too deeply"):
        devalue.revive(arr)


def test_recursion_error_becomes_a_payload_error(monkeypatch):
    monkeypatch.setattr(devalue, "MAX_DEPTH", 10**6)
    arr = [["Set", i + 1] for i in range(20000)] + ["leaf"]
    with pytest.raises(PayloadError, match="too deeply"):
        devalue.revive(arr)

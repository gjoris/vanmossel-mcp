from vanmossel_mcp import geo


def test_known_and_fallback_postcodes():
    assert geo.lookup("2590")[0]
    assert geo.lookup(" 2590 ") == geo.lookup(2590)
    # a postcode missing from the table falls back to a lower one in the same hundred
    missing = next(str(n) for n in range(1001, 9999) if str(n) not in geo.postcodes() and str((n // 100) * 100) in geo.postcodes())
    assert geo.lookup(missing) is not None


def test_unknown_postcodes():
    assert geo.lookup("abc") is None
    assert geo.lookup("0000") is None


def test_haversine():
    assert geo.haversine_km(51.0, 4.0, 51.0, 4.0) == 0
    assert 110 < geo.haversine_km(50.0, 4.0, 51.0, 4.0) < 112


def test_fallback_skips_several_missing_codes():
    pcs = geo.postcodes()
    n = next(n for n in range(1002, 9999) if str(n) not in pcs and str(n - 1) not in pcs
             and any(str(c) in pcs for c in range((n // 100) * 100, n - 1)))
    assert geo.lookup(str(n)) is not None

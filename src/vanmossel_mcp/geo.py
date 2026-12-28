"""Belgian postcode -> approximate coordinates (GeoNames, CC BY 4.0)."""

from __future__ import annotations

import math
from functools import lru_cache
from importlib import resources


@lru_cache(maxsize=1)
def postcodes() -> dict[str, tuple[str, float, float]]:
    out: dict[str, tuple[str, float, float]] = {}
    text = resources.files(__package__).joinpath("data/be_postcodes.tsv").read_text("utf-8")
    for line in text.splitlines()[1:]:
        pc, place, lat, lon = line.split("\t")
        out[pc] = (place, float(lat), float(lon))
    return out


def lookup(postcode: str | int) -> tuple[str, float, float] | None:
    pc = str(postcode).strip()
    hit = postcodes().get(pc)
    if hit:
        return hit
    # Some postcodes (e.g. company/PO codes) are missing; fall back to the
    # nearest lower code in the same hundred, which is usually the same area.
    if pc.isdigit() and len(pc) == 4:
        n = int(pc)
        for cand in range(n - 1, (n // 100) * 100 - 1, -1):
            hit = postcodes().get(str(cand))
            if hit:
                return hit
    return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))

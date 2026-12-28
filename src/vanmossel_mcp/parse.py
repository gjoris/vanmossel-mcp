"""Turn Van Mossel's Nuxt payloads into plain car, branch and detail records.

Every value here comes from a third-party page and is treated as untrusted
data: it is read, type-checked and copied, never executed or followed.
"""

from __future__ import annotations

import html as htmllib
import re
import unicodedata
from typing import Any

from . import equipment
from .devalue import PayloadError, payload

BASE_URL = "https://www.vanmossel.be"
LIST_PATH = "/voorraad"
BRANCHES_PATH = "/vestigingen"

CATEGORIES = ("used", "demo", "new")


class ParseError(ValueError):
    pass


# ---------------------------------------------------------------- helpers


def _g(d: Any, *path: str | int) -> Any:
    for p in path:
        if isinstance(p, int):
            if not isinstance(d, list) or not -len(d) <= p < len(d):
                return None
        elif not isinstance(d, dict):
            return None
        d = d[p] if isinstance(p, int) else d.get(p)
    return d


def _s(v: Any) -> str | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        v = re.sub(r"\s+", " ", v).strip()
        return v or None
    return None


def _int(v: Any) -> int | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v)
    if isinstance(v, str):
        digits = re.sub(r"[^\d]", "", v.split(",")[0])
        return int(digits) if digits else None
    return None


def _num(v: Any) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        m = re.search(r"\d+(?:[.,]\d+)?", v)
        return float(m.group(0).replace(",", ".")) if m else None
    return None


def norm(text: Any) -> str:
    """Lower-case, accents stripped, punctuation to spaces: 'Scénic E-Tech' -> 'scenic e tech'."""
    s = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def strip_html(text: Any) -> str:
    s = re.sub(r"<[^>]*>", " ", str(text or ""))
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()


def _data_entry(pl: dict[str, Any], prefix: str) -> Any:
    data = pl.get("data")
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(k, str) and k.startswith(prefix):
                return v
    return None


def _load(html: str) -> dict[str, Any]:
    try:
        return payload(html)
    except PayloadError as e:
        raise ParseError(str(e)) from None


# ---------------------------------------------------------------- list pages


_REFRESH_RE = re.compile(r"<meta[^>]+http-equiv=[\"']?refresh", re.I)


def parse_list(html: str) -> dict[str, Any]:
    """{total, cars: [raw vehicle dicts], brand_options: [...]} from a /voorraad page.

    Past the last page the site answers with a tiny page that only redirects
    (meta refresh) to the last page; that is returned as an empty list.
    """
    if "__NUXT_DATA__" not in html and _REFRESH_RE.search(html):
        return {"total": 0, "cars": [], "brand_options": [], "past_end": True}
    pl = _load(html)
    vf = _data_entry(pl, "vehicle-fetch-")
    if not isinstance(vf, dict) or not isinstance(vf.get("vehicles"), list):
        raise ParseError("the stock page has no vehicle list (the site may have rejected a filter)")
    cars = [v for v in vf["vehicles"] if isinstance(v, dict) and _s(v.get("id"))]
    total = _int(vf.get("amount"))
    return {
        "total": total if total is not None else len(cars),
        "cars": cars,
        "brand_options": brand_options(_data_entry(pl, "filter-fetch-")),
    }


def brand_options(filters: Any) -> list[dict[str, Any]]:
    """The site's brand/model filter values: [{value, label, parent}] ('volkswagen/id.3')."""
    out: list[dict[str, Any]] = []
    if not isinstance(filters, list):
        return out
    for f in filters:
        if not isinstance(f, dict) or f.get("internalFilterKey") != "brand":
            continue
        for o in f.get("options") or []:
            value, label = _s(_g(o, "value")), _s(_g(o, "display_value"))
            if not value or not label:
                continue
            parent = value.split("/", 1)[0] if "/" in value else None
            out.append({"value": value, "label": label, "parent": parent, "amount": _int(_g(o, "amount"))})
    return out


def price_of(price: Any) -> tuple[int | None, str | None, bool]:
    """(EUR amount or None, text as shown, excl. VAT?) from a vehicle's `price.purchase`."""
    pur = _g(price, "purchase")
    text = _s(_g(pur, "formatted"))
    amount = _int(_g(pur, "amount"))
    if amount is None and text and re.search(r"\d", text):
        amount = _int(text)
    suffix = (_s(_g(pur, "suffix")) or "").lower()
    excl = "excl" in suffix or "htva" in suffix or "hors tva" in suffix
    return amount, text, excl


VAT = 0.21
_SOH_RE = re.compile(r"\b(?:SoH|state of health|batterijgezondheid|accuconditie)\s*:?\s*(\d{2,3}(?:[.,]\d+)?)\s*%", re.I)


def soh_from_text(text: str | None) -> tuple[float, str] | None:
    """(percentage, matched text) for 'SOH 94,4%' and similar, when 50-100%."""
    m = _SOH_RE.search(text or "")
    if not m:
        return None
    pct = float(m.group(1).replace(",", "."))
    return (pct, m.group(0)) if 50 <= pct <= 100 else None


def incl_vat(price: int | None, excl: bool) -> int | None:
    """The price with Belgian VAT (21%) added when the site shows it excluding VAT."""
    if price is None or not excl:
        return price
    return round(price * (1 + VAT))


def _spec(specs: Any, kind: str) -> Any:
    for s in specs or []:
        if _g(s, "type") == kind:
            return _g(s, "value")
    return None


def car_url(car_id: str, slug: str | None) -> str:
    return f"{BASE_URL}{LIST_PATH}/{car_id}" + (f"-{slug}" if slug else "")


def summarize(rec: dict[str, Any], branches: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """A compact search result from a list-page vehicle."""
    cid = _s(rec.get("id")) or ""
    price, price_text, excl = price_of(rec.get("price"))
    adv = rec.get("advertiser") if isinstance(rec.get("advertiser"), dict) else {}
    branch_id = _s(adv.get("id"))
    b = (branches or {}).get(branch_id or "")
    soh = _spec(rec.get("evSpecs"), "battery_health")
    out: dict[str, Any] = {
        "id": cid,
        "url": car_url(cid, _s(rec.get("slug"))),
        "brand": _s(rec.get("brand")),
        "model": _s(rec.get("model")),
        "version": _s(rec.get("type")),
        "category": _s(_g(rec, "condition", "formatted", "key")),
        "year": _int(rec.get("year")),
        "km": _int(_g(rec, "condition", "odometer", "value_in_km")),
        "price_eur": price,
        "price_text": price_text,
        "price_excl_vat": excl,
        "price_incl_vat_eur": incl_vat(price, excl),
        "fuel": _s(_spec(rec.get("specs"), "fuel")),
        "transmission": _s(_spec(rec.get("specs"), "transmission_type")),
        "battery_kwh": _num(_spec(rec.get("evSpecs"), "battery_capacity")),
        "battery_soh_pct": _num(soh) if soh is not None else (h[0] if (h := soh_from_text(_s(rec.get("type")))) else None),
        "range_km": _int(_spec(rec.get("evSpecs"), "range")),
        "availability": status_hint(_s(rec.get("type")), "version"),
        "branch": {
            "id": branch_id,
            "name": _s(adv.get("name")),
            "city": b["city"] if b else None,
            "postcode": b["postcode"] if b else None,
        },
    }
    return out


# ---------------------------------------------------------------- branches


def _branch(loc: dict[str, Any]) -> dict[str, Any] | None:
    bid = _s(loc.get("id"))
    if not bid:
        return None
    addr = loc.get("address") if isinstance(loc.get("address"), dict) else {}
    lat, lon = _num(_g(loc, "coordinates", "lat")), _num(_g(loc, "coordinates", "lng"))
    street = " ".join(x for x in (_s(addr.get("street")), _s(addr.get("houseNumber"))) if x) or None
    pc = _s(addr.get("postalCode"))
    if pc:
        m = re.search(r"\d{4}", pc)
        pc = m.group(0) if m else pc
    tags = loc.get("tags") if isinstance(loc.get("tags"), list) else []
    services = [s for s in (_s(_g(x, "title")) for x in loc.get("services") or []) if s]
    hours = None
    for oh in loc.get("openingHours") or []:
        if isinstance(oh, dict):
            days = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
            hours = {d: _s(oh.get(d)) for d in days}
            break
    return {
        "id": bid,
        "slug": _s(loc.get("slug")),
        "name": _s(loc.get("title")) or _s(loc.get("locationTitle")),
        "street": street,
        "postcode": pc,
        "city": _s(addr.get("city")),
        "country": (_s(addr.get("country")) or "").upper() or None,
        "lat": lat,
        "lon": lon,
        "phone": _s(_g(loc, "contact", "phoneNumber")),
        "email": _s(_g(loc, "contact", "emailSales")) or _s(_g(loc, "contact", "email")),
        "services": services,
        "location_types": [t for t in (_s(_g(x, "title")) for x in tags if _g(x, "tagTypeObject", "title") == "Location") if t],
        "opening_hours": hours,
    }


def _location_lists(pl: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """Every `{data: [location, ...]}` block in the payload (keys are random hashes)."""
    out = []
    data = pl.get("data")
    for v in (data.values() if isinstance(data, dict) else []):
        lst = _g(v, "data")
        if isinstance(lst, list) and lst and all(isinstance(x, dict) and "coordinates" in x and "id" in x for x in lst):
            out.append(lst)
    return out


def parse_branches(html: str) -> dict[str, dict[str, Any]]:
    """All branches on /vestigingen, by advertiser id (VMV....)."""
    out: dict[str, dict[str, Any]] = {}
    for lst in _location_lists(_load(html)):
        for loc in lst:
            b = _branch(loc)
            if b:
                out[b["id"]] = b
    if not out:
        raise ParseError("the branch page has no branch list")
    return out


# ---------------------------------------------------------------- detail pages


def parse_detail(html: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """(raw vehicle, its branch or None) from a /voorraad/<id> page."""
    pl = _load(html)
    rec = _data_entry(pl, "vehicle-detail-")
    if not isinstance(rec, dict) or not _s(rec.get("id")):
        raise ParseError("the page has no vehicle details")
    adv_id = _s(rec.get("advertiserId")) or _s(_g(rec, "advertiser", "id"))
    branch = None
    for lst in _location_lists(pl):
        for loc in lst:
            if _s(loc.get("id")) == adv_id:
                branch = _branch(loc)
    return rec, branch


def _info(rec: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], dict[str, list[tuple[str, str]]]]:
    """(items by key, features by section key as (subsection title or "", text))."""
    items: dict[str, dict[str, Any]] = {}
    feats: dict[str, list[tuple[str, str]]] = {}
    for sec in rec.get("information") or []:
        skey = _s(_g(sec, "key")) or ""
        for sub in _g(sec, "subsections") or []:
            sub_title = _s(_g(sub, "title")) or ""
            for it in _g(sub, "items") or []:
                k = _s(_g(it, "key"))
                if k and k not in items:
                    items[k] = {
                        "section": skey,
                        "label": _s(_g(it, "label")),
                        "value": _g(it, "value"),
                        "display": _s(_g(it, "display_value")),
                    }
            for f in _g(sub, "features") or []:
                if (t := _s(f)):
                    feats.setdefault(skey, []).append((sub_title, t))
            if (h := strip_html(_g(sub, "htmlContent"))):
                feats.setdefault(skey, []).append((sub_title, h))
    return items, feats


def _val(items: dict[str, dict[str, Any]], key: str) -> Any:
    it = items.get(key)
    return it["value"] if it else None


def _disp(items: dict[str, dict[str, Any]], key: str) -> str | None:
    it = items.get(key)
    return it["display"] if it else None


_MONTHS_RE = re.compile(r"(\d{1,3})\s*maanden?\b[^.<]{0,40}?garantie|garantie[^.<]{0,40}?(\d{1,3})\s*maanden?", re.I)


def warranty(rec: dict[str, Any], items: dict[str, dict[str, Any]], category: str | None) -> dict[str, Any]:
    """Warranty from the 'Garantie' section, else the standard delivery package text."""
    lines = []
    for k, it in items.items():
        if it["section"] == "warranty":
            lines.append({"name": it["label"], "months": _int(it["value"]), "text": it["display"]})
    if lines:
        months = max((x["months"] for x in lines if x["months"] is not None), default=None)
        return {"months": months, "items": lines, "source": "warranty section of the car page"}
    for pkg in rec.get("delivery_packages") or []:
        text = strip_html(_g(pkg, "description", "html"))
        m = _MONTHS_RE.search(text)
        if m:
            months = int(m.group(1) or m.group(2))
            return {
                "months": months,
                "items": [{"name": _s(_g(pkg, "name")), "months": months, "text": text[:300]}],
                "source": "delivery package text (standard for this car type, not specific to this car)",
            }
    note = "new car: manufacturer warranty" if category == "new" else None
    return {"months": None, "items": [], "source": note}


_STATUS_RES = [
    ("sold", re.compile(r"\bverkocht\b|\bsold\b|\bvendu", re.I)),
    ("reserved", re.compile(r"\bgereserveerd\b|\breserved\b|\br[ée]serv[ée]", re.I)),
    ("expected", re.compile(r"\bverwacht\b|\bin aankomst\b|\bbinnenkort\b|\bexpected\b|\ben arrivage\b", re.I)),
]
_SCHEMA_STATUS = {
    "InStock": "available",
    "InStoreOnly": "available",
    "OnlineOnly": "available",
    "LimitedAvailability": "available",
    "SoldOut": "sold",
    "OutOfStock": "sold",
    "Discontinued": "sold",
    "PreOrder": "expected",
    "PreSale": "expected",
    "BackOrder": "expected",
    "Reserved": "reserved",
}


def status_hint(text: str | None, source: str) -> dict[str, Any] | None:
    """sold/reserved/expected when the text says so, else None."""
    for status, rx in _STATUS_RES:
        m = rx.search(text or "")
        if m:
            return {"status": status, "evidence": f"{source}: {m.group(0)}"}
    return None


def availability(rec: dict[str, Any], title: str) -> dict[str, Any]:
    """Status available/reserved/sold/expected/unknown with the evidence it came from.

    The site has no reserved flag: reserved, sold and expected cars are only
    recognisable from words in the title; sold cars usually just disappear (404).
    """
    if rec.get("deleted") is True:
        return {"status": "sold", "evidence": "page: vehicle marked deleted"}
    if hint := status_hint(title, "title"):
        return hint
    raw = _s(_g(rec, "structuredData", "schema", "offers", "availability", "@value")) or _s(
        _g(rec, "structuredData", "schema", "offers", "availability")
    )
    if raw:
        key = raw.rstrip("/").rsplit("/", 1)[-1]
        if key in _SCHEMA_STATUS:
            return {"status": _SCHEMA_STATUS[key], "evidence": f"schema.org availability: {key}"}
    return {"status": "unknown", "evidence": None}


def _soh(items: dict[str, dict[str, Any]], title: str) -> dict[str, Any]:
    pct = _num(_val(items, "powertrain.engine.energy.electricity.battery.condition"))
    if pct is not None:
        return {"soh_pct": pct, "soh_source": "battery section"}
    if hit := soh_from_text(title):
        return {"soh_pct": hit[0], "soh_source": f"title: {hit[1]}"}
    return {"soh_pct": None, "soh_source": None}


def detail(rec: dict[str, Any], branch: dict[str, Any] | None) -> dict[str, Any]:
    """The full get_car result."""
    cid = _s(rec.get("id")) or ""
    items, feats = _info(rec)
    price, price_text, excl = price_of(rec.get("price"))
    title = _s(_g(rec, "description", "title")) or " ".join(
        x for x in (_s(rec.get("brand")), _s(rec.get("model")), _s(rec.get("type"))) if x
    )
    category = _s(rec.get("category"))
    equipment_lines = [f"{sec}: {t}" if sec else t for (sec, t) in feats.get("equipment", [])]
    other_lines = [t for k, v in feats.items() if k != "equipment" for (_, t) in v]
    usps = [u for u in (_s(x) for x in rec.get("usps") or []) if u]
    extras = [strip_html(f"{_g(p, 'name') or ''}: {_g(p, 'description', 'html') or ''}") for p in rec.get("delivery_packages") or []]
    extras += [s for s in (_s(_g(b, "title")) or _s(b) for b in rec.get("additionalBenefits") or []) if s]
    flags = equipment.flags(
        title=" ".join(x for x in (title, _s(rec.get("supplement"))) if x),
        equipment=[t for (_, t) in feats.get("equipment", [])] + other_lines + usps,
        extras=extras,
    )
    first_reg = _s(_val(items, "history.first_registration.date")) or _s(_g(rec, "specs", "registration_date"))
    towing = _int(_val(items, "weights.trailer_load.braked"))
    seller = _g(rec, "structuredData", "schema", "offers", "seller")
    if branch is None and isinstance(seller, dict):
        addr = seller.get("address") if isinstance(seller.get("address"), dict) else {}
        branch = {
            "id": _s(rec.get("advertiserId")),
            "name": _s(seller.get("name")),
            "street": _s(addr.get("streetAddress")),
            "postcode": _s(addr.get("postalCode")),
            "city": _s(addr.get("addressLocality")),
            "country": (_s(addr.get("addressCountry")) or "").upper() or None,
            "lat": None,
            "lon": None,
            "phone": _s(seller.get("telephone")),
            "email": None,
        }
    out: dict[str, Any] = {
        "id": cid,
        "url": car_url(cid, _s(rec.get("slug"))),
        "title": title,
        "brand": _s(rec.get("brand")),
        "model": _s(rec.get("model")),
        "version": _s(rec.get("type")),
        "category": category,
        "availability": availability(rec, title),
        "price_eur": price,
        "price_text": price_text,
        "price_excl_vat": excl,
        "price_incl_vat_eur": incl_vat(price, excl),
        "first_registration": first_reg,
        "year": _int(_val(items, "general.year")) or _int(_g(rec, "tracking", "build_year")),
        "km": _int(_g(rec, "condition", "mileage", "unformatted")) or _int(_val(items, "condition.odometer.value_in_km")),
        "fuel": _s(_g(rec, "fuel", "display_value")),
        "power_kw": _int(_g(rec, "specs", "power_in_kw")),
        "transmission": _disp(items, "powertrain.transmission.formatted"),
        "drive": _disp(items, "powertrain.axles.driven_wheels"),
        "battery": {
            "capacity_kwh": _num(_val(items, "powertrain.engine.energy.electricity.battery.capacity")),
            **_soh(items, " ".join(x for x in (title, _s(rec.get("supplement"))) if x)),
            "ac_charging_kw": _num(_val(items, "powertrain.engine.energy.electricity.battery.charging_power")),
            "dc_charging_kw": _num(_val(items, "powertrain.engine.energy.electricity.battery.fast_charging_power")),
            "wltp_range_km": _int(_val(items, "powertrain.engine.energy.range.electric.wltp.combined"))
            or _int(_val(items, "overview.range")),
        },
        "owners": _int(_val(items, "history.previous_owner_count")),
        "car_pass_url": _s(_g(rec, "specs", "mileage_verification", "car_pass_url")),
        "vin": _s(_g(rec, "specs", "vin")),
        "colour": _disp(items, "body.colour.formatted"),
        "towing_capacity_braked_kg": towing,
        **flags,
        "warranty": warranty(rec, items, category),
        "highlights": usps,
        "equipment": equipment_lines,
        "branch": branch,
    }
    return out

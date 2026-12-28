"""Tri-state equipment flags with the text that set them.

`True` means the title or the equipment list names the option, `False` means
the text explicitly says it is absent, and `None` means it is not mentioned
(which says nothing about whether the car has it).
"""

from __future__ import annotations

import re
from typing import Any

_NEG = r"\b(?:zonder|geen|niet|sans|pas de|without|no)\s+(?:\w+\s+){0,2}?"

HEAT_PUMP = re.compile(r"warmte\s*-?\s*pomp|heat\s*-?\s*pump|pompe\s+[àa]\s+chaleur|w[äa]rmepumpe", re.I)
HEAT_PUMP_TITLE = re.compile(r"\bWP\b|" + HEAT_PUMP.pattern, re.I)
HEAT_PUMP_NEG = re.compile(_NEG + "(?:" + HEAT_PUMP.pattern + ")", re.I)

TOW = re.compile(r"trek\s*-?\s*haak|attelage|tow\s*-?\s*(?:bar|hook|hitch)|anh[äa]ngerkupplung|aanhangwagenhaak", re.I)
TOW_NEG = re.compile(_NEG + "(?:" + TOW.pattern + ")", re.I)
TOW_PREPARED = re.compile(
    r"voorbereid\w*\s+(?:\w+\s+){0,2}?(?:voor\s+)?(?:een\s+)?(?:" + TOW.pattern + r")|(?:" + TOW.pattern
    + r")\s*-?\s*voorbereid\w*|pr[ée]paration\s+(?:pour\s+)?(?:l'\s*)?attelage|pr[ée]-?[ée]quip\w*\s+(?:pour\s+)?attelage"
    r"|(?:" + TOW.pattern + r")\s*(?:pre-?wiring|preparation)|prepared\s+for\s+(?:a\s+)?tow"
    # wiring only: a loom or pre-wiring for a hitch, not the hitch itself
    r"|kabelboom|bekabeling|faisceau|pr[ée]-?c[âa]blage|wiring\s+(?:harness|kit)",
    re.I,
)
TOW_ACCESSORY = re.compile(
    r"(?:" + TOW.pattern + r")[^.;|]{0,40}?(?:als\s+optie|optioneel|op\s+aanvraag|meerprijs|accessoire|en\s+option|optional)"
    r"|accessoire\w*\s*:?\s*(?:\w+\s+){0,2}?(?:" + TOW.pattern + ")",
    re.I,
)
# A bike carrier "for the tow hitch" says nothing about a hitch on the car.
TOW_IGNORE = re.compile(
    r"(?:fietsdrager|fietsendrager|porte-?v[ée]los?|bike\s*(?:carrier|rack))\w*\s+(?:\w+\s+){0,2}?(?:" + TOW.pattern + ")",
    re.I,
)

CAM360 = re.compile(
    r"360\s*°?\s*-?\s*(?:graden\s*)?-?\s*(?:cam[eé]ra|view|zicht|beeld|omgevingscamera|parkeercamera|kamera)"
    r"|(?:cam[eé]ra'?s?|kamera|vision|view)\s*-?\s*360|surround\s*-?\s*view|around\s*-?\s*view|area\s*-?\s*view"
    r"|bird'?s?\s*-?\s*eye|top\s*-?\s*view\s*camera|omgevingscamera|rondomzicht\w*|rondom\s*camera"
    r"|panoramic\s+view\s+monitor|vision\s+p[ée]riph[ée]rique|360\s*°",
    re.I,
)
CAM360_NEG = re.compile(_NEG + "(?:" + CAM360.pattern + ")", re.I)


def _first(rx: re.Pattern[str], lines: list[str]) -> tuple[str, str] | None:
    for line in lines:
        m = rx.search(line)
        if m:
            return line, m.group(0)
    return None


def _clip(text: str, n: int = 160) -> str:
    return text if len(text) <= n else text[: n - 1] + "…"


def _flag(name: str, pos: re.Pattern[str], neg: re.Pattern[str], title_rx: re.Pattern[str],
          title: str, equipment: list[str]) -> tuple[dict[str, Any], str | None]:
    """(flag + evidence, the whole line that matched)."""
    if (hit := _first(neg, equipment)):
        return {name: False, f"{name}_evidence": f"equipment: {_clip(hit[0])}"}, hit[0]
    if (hit := _first(pos, equipment)):
        return {name: True, f"{name}_evidence": f"equipment: {_clip(hit[0])}"}, hit[0]
    if (m := neg.search(title)):
        return {name: False, f"{name}_evidence": f"title: {m.group(0)}"}, title
    if (m := title_rx.search(title)):
        return {name: True, f"{name}_evidence": f"title: {m.group(0)}"}, title
    return {name: None, f"{name}_evidence": None}, None


def flags(title: str, equipment: list[str], extras: list[str] | None = None) -> dict[str, Any]:
    """heat_pump, tow_hitch (+ tow_hitch_type) and camera_360.

    `tow_hitch` is True only for a fitted hitch; a car that is only prepared for
    one, or offers one as a paid extra, has `tow_hitch` None and `tow_hitch_type`
    "prepared" or "accessory".
    """
    extras = extras or []
    out: dict[str, Any] = {}
    out.update(_flag("heat_pump", HEAT_PUMP, HEAT_PUMP_NEG, HEAT_PUMP_TITLE, title, equipment)[0])

    tow_lines = [x for x in equipment if not TOW_IGNORE.search(x)]
    tow, line = _flag("tow_hitch", TOW, TOW_NEG, TOW, title, tow_lines)
    kind = None
    if tow["tow_hitch"] and line:
        kind = "prepared" if TOW_PREPARED.search(line) else "accessory" if TOW_ACCESSORY.search(line) else "fitted"
        if kind != "fitted":  # mentioned, but not on the car (yet)
            tow["tow_hitch"] = None
    elif tow["tow_hitch"] is None and (hit := _first(TOW, [x for x in extras if not TOW_IGNORE.search(x)])):
        tow = {"tow_hitch": None, "tow_hitch_evidence": f"offered as extra: {_clip(hit[0])}"}
        kind = "accessory"
    tow["tow_hitch_type"] = kind
    out.update(tow)

    out.update(_flag("camera_360", CAM360, CAM360_NEG, CAM360, title, equipment)[0])
    return out

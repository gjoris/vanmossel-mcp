"""Decode the `__NUXT_DATA__` payload of a Nuxt page.

Nuxt serialises its state with `devalue`: a flat JSON array in which every
value refers to other entries by index. This module only reads that JSON and
resolves the indices; nothing in the payload is ever evaluated. Unknown
wrapper types are kept as plain data.
"""

from __future__ import annotations

import json
import re
from typing import Any

_SCRIPT_RE = re.compile(
    r"<script\b[^>]*\bid=[\"']__NUXT_DATA__[\"'][^>]*>(.*?)</script>", re.S | re.I
)

# devalue's special negative indices
_HOLE, _UNDEFINED, _NAN, _POS_INF, _NEG_INF, _NEG_ZERO = -2, -1, -3, -4, -5, -6
_SPECIAL: dict[int, Any] = {_UNDEFINED: None, _HOLE: None, _NAN: None, _POS_INF: None, _NEG_INF: None, _NEG_ZERO: 0}
# Vue/Nuxt reducers that wrap a single value
_WRAPPERS = {"Reactive", "ShallowReactive", "Ref", "ShallowRef", "EmptyRef", "EmptyShallowRef", "NuxtError", "Island"}
MAX_DEPTH = 150  # real pages nest about 30 levels; each level uses up to 3 frames


class PayloadError(ValueError):
    pass


def extract(html: str) -> list[Any]:
    """The raw devalue array from the page, or PayloadError."""
    m = _SCRIPT_RE.search(html)
    if not m:
        raise PayloadError("page has no __NUXT_DATA__ payload")
    try:
        arr = json.loads(m.group(1))
    except ValueError:
        raise PayloadError("__NUXT_DATA__ is not valid JSON") from None
    if not isinstance(arr, list) or not arr:
        raise PayloadError("__NUXT_DATA__ is not a devalue array")
    return arr


def revive(arr: list[Any]) -> Any:
    """Resolve a devalue array into nested dicts and lists (shared refs stay shared)."""
    memo: dict[int, Any] = {}

    def ref(i: Any, depth: int) -> Any:
        if not isinstance(i, int) or isinstance(i, bool):
            raise PayloadError(f"bad reference {i!r}")
        if i < 0:
            return _SPECIAL.get(i)
        if i >= len(arr):
            raise PayloadError(f"reference {i} out of range")
        if i in memo:
            return memo[i]
        if depth > MAX_DEPTH:
            raise PayloadError("payload nested too deeply")
        v = arr[i]
        if isinstance(v, dict):
            out: dict[str, Any] = {}
            memo[i] = out
            for k, x in v.items():
                out[k] = ref(x, depth + 1)
            return out
        if isinstance(v, list):
            if v and isinstance(v[0], str):
                return _typed(i, v, depth)
            lst: list[Any] = []
            memo[i] = lst
            for x in v:
                lst.append(ref(x, depth + 1))
            return lst
        memo[i] = v
        return v

    def _key(k: Any, depth: int) -> str:
        # Only primitive keys are spelled out; an object key becomes "#<index>",
        # so a shared structure is never expanded (and repr'd) again.
        key = ref(k, depth + 1)
        if key is None or isinstance(key, (str, int, float, bool)):
            return str(key)
        return f"#{k}"

    def _typed(i: int, v: list[Any], depth: int) -> Any:
        tag = v[0]
        if tag in _WRAPPERS:
            memo[i] = None  # a self-referencing wrapper resolves to None
            r = ref(v[1], depth + 1) if len(v) > 1 else None
            memo[i] = r
            return r
        if tag in ("Date", "BigInt", "RegExp", "URL"):
            r = v[1] if len(v) > 1 else None
        elif tag == "Set":
            r = []
            memo[i] = r
            for x in v[1:]:
                r.append(ref(x, depth + 1))
            return r
        elif tag == "Map":
            r = {}
            memo[i] = r
            for k, x in zip(v[1::2], v[2::2]):
                r[_key(k, depth)] = ref(x, depth + 1)
            return r
        elif tag == "null":  # object without prototype: ["null", key, value, ...]
            r = {}
            memo[i] = r
            for k, x in zip(v[1::2], v[2::2]):
                r[str(k)] = ref(x, depth + 1)
            return r
        else:  # unknown reducer: keep its argument as data
            memo[i] = None
            r = ref(v[1], depth + 1) if len(v) > 1 else None
        memo[i] = r
        return r

    try:
        return ref(0, 0)
    except RecursionError:
        raise PayloadError("payload nested too deeply") from None


def payload(html: str) -> dict[str, Any]:
    """The revived Nuxt payload of a page (keys `data`, `state`, ...)."""
    root = revive(extract(html))
    if not isinstance(root, dict):
        raise PayloadError("__NUXT_DATA__ root is not an object")
    return root

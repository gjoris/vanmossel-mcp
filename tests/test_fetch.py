import asyncio
import json
import os

import httpx
import pytest

from vanmossel_mcp import fetch
from vanmossel_mcp.fetch import Fetcher, FetchError


def make(handler):
    return Fetcher(transport=httpx.MockTransport(handler))


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    real_sleep = asyncio.sleep

    async def fake_sleep(s):
        waited.append(s)
        await real_sleep(0)  # still yield, so concurrent callers interleave

    monkeypatch.setattr(fetch.asyncio, "sleep", fake_sleep)
    return waited


def test_caches_and_throttles(sleeps):
    hits = []

    def handler(req):
        hits.append(str(req.url))
        return httpx.Response(200, text=f"page {req.url.params.get('page')}")

    f = make(handler)

    async def go():
        a = await f.get_text("/x", {"page": "1"})
        b = await f.get_text("/x", {"page": "1"})
        c = await f.get_text("/x", {"page": "2"})
        return a, b, c

    assert asyncio.run(go()) == ("page 1", "page 1", "page 2")
    assert len(hits) == 2
    assert hits[0].startswith("https://www.vanmossel.be/x?")
    assert len(sleeps) == 1 and 0 < sleeps[0] <= fetch.MIN_INTERVAL_S


def test_sends_browser_headers(sleeps):
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, text="ok")

    asyncio.run(make(handler).get_text("/"))
    assert "Mozilla" in seen["user-agent"] and seen["accept-language"].startswith("nl-BE")


def test_cache_hit_inside_lock(sleeps):
    """Two concurrent callers for the same URL cause one request."""
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text="x")

    f = make(handler)

    async def go():
        await f.get_text("/warm")  # makes the next request wait for the throttle
        return await asyncio.gather(f.get_text("/same"), f.get_text("/same"))

    assert asyncio.run(go()) == ["x", "x"]
    assert len(hits) == 2


def test_cache_expires(monkeypatch, sleeps):
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text="x")

    f = make(handler)
    asyncio.run(f.get_text("/a"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(f.get_text("/a"))
    assert len(hits) == 2


def test_cache_evicts_oldest(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_CACHE_ENTRIES", 2)
    f = make(lambda req: httpx.Response(200, text=req.url.path))

    async def go():
        for p in ("/1", "/2", "/3"):
            await f.get_text(p)

    asyncio.run(go())
    assert len(f._cache) == 2 and not any(k.endswith("/1") for k in f._cache)


@pytest.mark.parametrize(
    "status,match",
    [(404, "not found"), (403, "rate-limiting"), (429, "rate-limiting"), (500, "HTTP 500")],
)
def test_http_errors(status, match, sleeps):
    with pytest.raises(FetchError, match=match):
        asyncio.run(make(lambda req: httpx.Response(status)).get_text("/e"))


def test_too_large(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 3)
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(lambda req: httpx.Response(200, text="abcdef")).get_text("/big"))


def test_network_error(sleeps):
    def handler(req):
        raise httpx.ConnectError("boom")

    with pytest.raises(FetchError, match="network error"):
        asyncio.run(make(handler).get_text("/n"))


# ---------------------------------------------------------------- disk cache

def counting(text="page"):
    hits = []

    def handler(req):
        hits.append(1)
        return httpx.Response(200, text=text)

    return hits, handler


def test_disk_cache_survives_a_new_process(isolated_cache, sleeps):
    hits, handler = counting("hello")
    assert asyncio.run(make(handler).get_text("/p")) == "hello"
    # a new Fetcher (a new MCP session) reads from disk
    assert asyncio.run(make(handler).get_text("/p")) == "hello"
    assert len(hits) == 1
    assert list(isolated_cache.glob("*.json"))


def test_disk_cache_expires(monkeypatch, sleeps):
    hits, handler = counting()
    asyncio.run(make(handler).get_text("/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(make(handler).get_text("/p"))
    assert len(hits) == 2


@pytest.mark.parametrize("status", [429, 403, 500])
def test_stale_copy_is_used_when_the_site_fails(monkeypatch, status, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text("/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    assert asyncio.run(make(lambda req: httpx.Response(status)).get_text("/p")) == "old"


def test_stale_copy_is_used_on_network_error(monkeypatch, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text("/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)

    def down(req):
        raise httpx.ConnectError("down")

    assert asyncio.run(make(down).get_text("/p")) == "old"


def test_too_old_stale_copy_is_not_used(monkeypatch, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text("/p"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    monkeypatch.setattr(fetch, "STALE_MAX_S", -1)
    with pytest.raises(FetchError, match="HTTP 500"):
        asyncio.run(make(lambda req: httpx.Response(500)).get_text("/p"))


def test_sold_car_is_not_served_from_stale_cache(monkeypatch, sleeps):
    asyncio.run(make(lambda req: httpx.Response(200, text="old")).get_text("/car"))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    with pytest.raises(FetchError, match="not found"):
        asyncio.run(make(lambda req: httpx.Response(404)).get_text("/car"))


def test_corrupt_or_foreign_cache_files_are_ignored(isolated_cache, sleeps):
    f = make(lambda req: httpx.Response(200, text="x"))
    key = str(httpx.URL("/p"))
    path = f.disk._path(key)
    isolated_cache.mkdir(parents=True, exist_ok=True)
    for content in ("not json", '["list"]', '{"key": "other", "t": 1, "text": "x"}',
                    json.dumps({"key": key, "t": "yesterday", "text": "x"}),
                    json.dumps({"key": key, "t": 1, "text": 5})):
        path.write_text(content)
        assert f.disk.get(key) is None


def test_unwritable_cache_dir_is_not_an_error(tmp_path, sleeps):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    f = Fetcher(transport=httpx.MockTransport(lambda req: httpx.Response(200, text="ok")), cache_dir=blocker / "sub")
    assert asyncio.run(f.get_text("/p")) == "ok"


def test_prune_removes_old_files(isolated_cache, monkeypatch):
    isolated_cache.mkdir(parents=True)
    old = isolated_cache / "old.json"
    new = isolated_cache / "new.json"
    old.write_text("{}")
    new.write_text("{}")
    os.utime(old, (1, 1))
    Fetcher()
    assert not old.exists() and new.exists()


def test_prune_ignores_files_it_cannot_remove(isolated_cache, monkeypatch):
    isolated_cache.mkdir(parents=True)
    old = isolated_cache / "a.json"
    old.write_text("{}")
    os.utime(old, (1, 1))

    def locked(self, *a, **k):
        raise PermissionError

    monkeypatch.setattr(fetch.Path, "unlink", locked)
    fetch.DiskCache(isolated_cache).prune(1, 10)
    assert old.exists()


@pytest.mark.parametrize("value", ["", "off", "0", "none", "OFF"])
def test_cache_can_be_disabled(monkeypatch, value, sleeps):
    monkeypatch.setenv("VANMOSSEL_CACHE_DIR", value)
    f = make(lambda req: httpx.Response(200, text="memory only"))
    assert f.disk is None
    assert asyncio.run(f.get_text("/p")) == "memory only"


def test_default_cache_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("VANMOSSEL_CACHE_DIR")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert fetch.default_cache_dir() == tmp_path / "vanmossel-mcp"
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert fetch.default_cache_dir() == fetch.Path.home() / ".cache" / "vanmossel-mcp"


@pytest.mark.parametrize("path", ["/api/vehicles", "/fr/api/x", "/cdn-cgi/l", "https://evil.example/", "//evil.example/x"])
def test_refuses_robots_disallowed_and_foreign_paths(path, sleeps):
    hits = []
    f = make(lambda req: hits.append(1) or httpx.Response(200, text="x"))
    with pytest.raises(FetchError, match="refusing"):
        asyncio.run(f.get_text(path))
    assert not hits


def test_a_page_can_have_its_own_ttl(monkeypatch, sleeps):
    hits, handler = counting()
    f = make(handler)
    asyncio.run(f.get_text("/vestigingen", ttl=3600))
    monkeypatch.setattr(fetch, "CACHE_TTL_S", -1)
    asyncio.run(f.get_text("/vestigingen", ttl=3600))
    assert len(hits) == 1
    asyncio.run(f.get_text("/vestigingen"))
    assert len(hits) == 2


def redirecting(chain):
    """A handler that answers each path in `chain` with a redirect to the next value."""
    seen = []

    def handler(req):
        seen.append(str(req.url))
        target = chain.get(req.url.path)
        if target is None:
            return httpx.Response(200, text=f"page {req.url.path}")
        return httpx.Response(301, headers={"Location": target})

    return seen, handler


def test_follows_redirects_on_the_site(sleeps):
    seen, handler = redirecting({"/voorraad/1-1": "/voorraad/1-1-slug"})
    assert asyncio.run(make(handler).get_text("/voorraad/1-1")) == "page /voorraad/1-1-slug"
    assert len(seen) == 2


@pytest.mark.parametrize(
    "target",
    ["https://evil.example/x", "https://www.vanmossel.be/api/vehicles", "/fr/api/x", "http://www.vanmossel.be.evil.example/"],
)
def test_refuses_redirects_off_the_site_or_to_disallowed_paths(target, sleeps):
    seen, handler = redirecting({"/voorraad/1-1": target})
    with pytest.raises(FetchError, match="refusing redirect"):
        asyncio.run(make(handler).get_text("/voorraad/1-1"))
    assert len(seen) == 1


def test_too_many_redirects(sleeps):
    seen, handler = redirecting({f"/r{i}": f"/r{i + 1}" for i in range(20)})
    with pytest.raises(FetchError, match="too many redirects"):
        asyncio.run(make(handler).get_text("/r0"))


def test_redirect_without_location(sleeps):
    with pytest.raises(FetchError, match="HTTP 302"):
        asyncio.run(make(lambda req: httpx.Response(302)).get_text("/x"))


class Chunks(httpx.AsyncByteStream):
    def __init__(self, n, size=1000):
        self.n, self.size, self.pulled = n, size, 0

    async def __aiter__(self):
        for _ in range(self.n):
            self.pulled += 1
            yield b"x" * self.size


def test_stops_reading_once_the_size_limit_is_passed(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 2500)
    body = Chunks(100)
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(lambda req: httpx.Response(200, stream=body)).get_text("/big"))
    assert body.pulled <= 4


def test_declared_length_over_the_limit_is_refused_before_reading(monkeypatch, sleeps):
    monkeypatch.setattr(fetch, "MAX_BYTES", 10)
    body = Chunks(5)
    resp = lambda req: httpx.Response(200, headers={"Content-Length": "5000"}, stream=body)
    with pytest.raises(FetchError, match="too large"):
        asyncio.run(make(resp).get_text("/big"))
    assert body.pulled == 0


def test_streamed_text_is_decoded_with_the_declared_charset(sleeps):
    resp = lambda req: httpx.Response(200, headers={"Content-Type": "text/html; charset=latin-1"}, content="café".encode("latin-1"))
    assert asyncio.run(make(resp).get_text("/c")) == "café"

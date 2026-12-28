"""Live smoke test over stdio: tools/list, EVs within 50 km of Berlaar (2590), one get_car.

    uv run python scripts/smoke_stdio.py
"""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "vanmossel-mcp"])
    async with Client(params, read_timeout_seconds=600) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool(
            "search_cars", {"fuel": "electric", "postcode": "2590", "radius_km": 50, "limit": 500}
        )
        if res.is_error:
            print("search error:", res.content[0].text)
            sys.exit(1)
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} EVs (used+demo) within 50 km of 2590 in {time.time() - t0:.1f}s; "
              f"site total {data['site_total']}, {data['pages_fetched']} pages, truncated={data.get('truncated')}")
        for c in data["cars"]:
            b = c["branch"]
            print(f"  {c['distance_km']:5.1f} km  {c['price_text'] or '-':>12}  {c['year']}  {c['km'] or 0:>7} km  "
                  f"{(c['brand'] or '') + ' ' + (c['model'] or ''):28.28} {c['category']:5} {b['name']}")
        if not data["cars"]:
            sys.exit(1)
        under = [c for c in data["cars"] if c["price_eur"] and c["price_eur"] <= 35000]
        res = await client.call_tool("get_car", {"car": under[0]["id"] if under else data["cars"][0]["id"]})
        if res.is_error:
            print("get_car error:", res.content[0].text)
            sys.exit(1)
        car = json.loads(res.content[0].text)
        print("get_car:", car["title"], "|", car["availability"], "| heat_pump", car["heat_pump"],
              car["heat_pump_evidence"], "| tow", car["tow_hitch"], car["tow_hitch_type"], "| 360", car["camera_360"],
              "| SoH", car["battery"]["soh_pct"], "| warranty", car["warranty"]["months"], "|", car["branch"]["name"],
              car["branch"]["phone"])
        res = await client.call_tool("list_branches", {"postcode": "2590", "radius_km": 25})
        print("branches within 25 km:", [b["name"] for b in json.loads(res.content[0].text)["branches"]])


if __name__ == "__main__":
    asyncio.run(main())

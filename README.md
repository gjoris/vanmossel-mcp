# vanmossel-mcp

Read-only MCP server for the Van Mossel Belgium car stock.

## Availability

The site has no field that says a car is reserved. `availability` is derived like this:

| Source | Status | Where |
|---|---|---|
| The page answers 404 | `get_car` fails with "probably sold or withdrawn" | `get_car` |
| `deleted: true` in the car record | `sold` | `get_car` |
| A word in the title or version: *verkocht*, *gereserveerd*, *verwacht*, *in aankomst*, *binnenkort* (and English/French equivalents) | `sold`, `reserved` or `expected` | `get_car` (title), `search_cars` (version) |
| schema.org `offers.availability` (`InStock`, `SoldOut`, `PreOrder`, …) | `available`, `sold` or `expected` | `get_car` |
| none of these | `unknown` (`get_car`) or `null` (`search_cars`) | |

So a car can be reserved without the site saying so: `available` only means the page lists it as in
stock. Call the branch before you drive there. `search_cars(available_only=True)` leaves out cars
whose version text marks them expected, reserved or sold.

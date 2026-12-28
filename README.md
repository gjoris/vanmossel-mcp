# vanmossel-mcp

[![ci](https://github.com/gjoris/vanmossel-mcp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/gjoris/vanmossel-mcp/actions/workflows/ci.yml?query=branch%3Amain)
[![release workflow](https://github.com/gjoris/vanmossel-mcp/actions/workflows/release.yml/badge.svg)](https://github.com/gjoris/vanmossel-mcp/actions/workflows/release.yml)
[![live canary](https://github.com/gjoris/vanmossel-mcp/actions/workflows/canary.yml/badge.svg)](https://github.com/gjoris/vanmossel-mcp/actions/workflows/canary.yml)
[![latest release](https://img.shields.io/github/v/release/gjoris/vanmossel-mcp?sort=semver)](https://github.com/gjoris/vanmossel-mcp/releases/latest)
[![coverage](https://img.shields.io/badge/coverage-100%25%20line%20%2B%20branch-brightgreen)](CONTRIBUTING.md#how-we-work-tdd-and-bdd)
[![python](https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white)](pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/vanmossel-mcp)](LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the Belgian car stock of
[Van Mossel](https://www.vanmossel.be/voorraad): used, demo and new cars of many brands at branches
all over Belgium (Antwerp, Limburg, Flemish Brabant, East and West Flanders).

It reads the public website politely. It does not log in, post forms or reserve cars.

## Tools

| Tool | What it does |
|---|---|
| `search_cars` | Searches by `brand`, `model`, `fuel` (`electric`, `petrol`, `diesel`, `hybrid`, `lpg`; Dutch words work too), `price_min`/`price_max`, `year_min`/`year_max` (build year), `km_max`, `types` (`used`, `demo`, `new` or `all`; default `used,demo`) and `postcode` + `radius_km`. `available_only` leaves out cars whose version text says *verwacht*, *gereserveerd* or *verkocht*. Each car has its price, km, battery capacity and state of health (when listed), branch and, with a postcode, `distance_km`. Results are sorted by distance (with a postcode) or by price. |
| `get_car` | Details for one car: `availability`, price (`price_excl_vat` for vans priced excl. VAT), first registration, battery (capacity, state of health, AC/DC charging, WLTP range), owners, Car-Pass link, VIN, braked towing capacity, warranty, equipment list, `heat_pump` / `tow_hitch` / `camera_360` flags with `*_evidence`, and the branch with address, coordinates, phone and e-mail. |
| `list_branches` | All branches with address, coordinates, phone and e-mail; filter by `postcode` + `radius_km` or by `name` (e.g. `"used cars"`). |

`get_car` takes an id from `search_cars` (`217796491-1`, or just `217796491`) or a full
`vanmossel.be/voorraad/...` URL.

### Equipment flags

`true` means the equipment list or the title names the option; `*_evidence` says which, e.g.
`"equipment: Ventilatiesysteem ... en warmtepomp"` or `"title: WP"`. `false` means the text says it
is absent (*zonder warmtepomp*, *geen trekhaak*). `null` means the option isn't mentioned, which says
nothing about whether the car has it.

`tow_hitch` is `true` only for a fitted hitch. `tow_hitch_type` is `fitted`, `prepared` (*voorbereid
voor trekhaak*, *trekhaakvoorbereiding*) or `accessory` (offered as an option or a paid extra); for
the last two `tow_hitch` stays `null`. `towing_capacity_braked_kg` is the car's rated towing
capacity, not proof of a hitch.

### Warranty

From the car's *Garantie* section (e.g. *SPOTiCAR Advanced, 12 maanden*). When that is missing, the
months come from the standard delivery package text (*12 maanden Van Mossel garantie*) and `source`
says so. New cars get `"new car: manufacturer warranty"`.

## Install

Requires [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/gjoris/vanmossel-mcp.git
cd vanmossel-mcp
uv sync
claude mcp add --scope user vanmossel -- uv run --directory "$PWD" vanmossel-mcp
```

Example prompt: *"Electric used cars within 50 km of postcode 2590, under €35,000, with a heat pump."*

## How it works

- **Stock lists:** `GET /voorraad?country=be&type=used,demo&fuel=electric&sorting=price&page=N` and,
  when asked, `acquisition_type=vanmossel.acquisition_type.purchase&price-buy=MIN-MAX`,
  `odometer=0-MAX`, `construction-year=MIN-MAX` and `brand=volkswagen,volkswagen/id.3`. The page is
  rendered by Nuxt; the cars are in the `__NUXT_DATA__` script, a [devalue](https://github.com/Rich-Harris/devalue)
  array that the server decodes as JSON (never evaluates). Page 1 has 23 cars, later pages 24.
  Brand and model are matched against the filter values the site lists on page 1. Past the last
  page the site redirects back to it; the server stops there.
- **Every filter is checked again locally**, so a filter the site ignores can't leak other cars in.
- **Car details:** `GET /voorraad/<id>`: the `vehicle-detail-*` record (specs, battery, history,
  warranty, equipment) and the branch record with coordinates and contact.
- **Branches:** `GET /vestigingen` lists every branch with its id, coordinates and contact; it is
  cached for 24 hours.
- **Distance:** a straight line from the centroid of your postcode to the branch. Postcode
  centroids are from [GeoNames](https://www.geonames.org/) (CC BY 4.0) in
  `src/vanmossel_mcp/data/be_postcodes.tsv`. The radius is applied locally on purpose: the
  site's branch filter uses other slugs than the branch list, so it silently drops cars
  ([#4](https://github.com/gjoris/vanmossel-mcp/issues/4)).

### Being polite

One request at a time, at least 1 s apart, a browser user agent, and a cache in memory and on disk
(`~/.cache/vanmossel-mcp`). When the site fails (network error, 403/429, 5xx) a cached copy up to a
day old is served. `robots.txt` disallows `/api/`; the server only reads the public HTML pages and
refuses those paths. An EV search around one postcode reads about 20 pages (~25 s on a cold cache).

### Settings

| Variable | Default | Meaning |
|---|---|---|
| `VANMOSSEL_MIN_INTERVAL_S` | `1.2` | seconds between requests (never below 1) |
| `VANMOSSEL_CACHE_TTL_S` | `900` | cache lifetime of stock and car pages |
| `VANMOSSEL_BRANCHES_TTL_S` | `86400` | cache lifetime of the branch list |
| `VANMOSSEL_STALE_MAX_S` | `86400` | oldest cached copy served when the site fails |
| `VANMOSSEL_CACHE_DIR` | `~/.cache/vanmossel-mcp` | disk cache; `off` disables it |
| `VANMOSSEL_MAX_PAGES` | `40` | most stock pages read per search (24 cars each) |

## Scope and fragile points

- Only the Belgian stock (`country=be`). The site also lists Dutch stock; it is out of scope.
- Prices "op aanvraag" have `price_eur: null` and are left out when a price filter is used.
- The parser depends on undocumented payload keys (`vehicle-fetch-*`, `vehicle-detail-*`, the
  branch list) and filter names. The weekly [live canary](.github/workflows/canary.yml) opens an
  issue when they change.
- Equipment lists are generated from manufacturer data and are often incomplete; dealers put key
  options in the title. Treat `null` flags as "ask the dealer".
- All content comes from a third-party site and is treated as untrusted data.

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

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md): TDD and BDD with a 100% line and branch coverage gate, and the
release process (a `vX.Y.Z` tag publishes a GitHub release). Changes are listed in
[CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE). Postcode data: GeoNames, CC BY 4.0.

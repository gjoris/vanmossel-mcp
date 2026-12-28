# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- `search_cars`: brand, model, fuel, price, build year, km, type (used/demo/new) and postcode +
  radius with straight-line distances; every filter is sent to the site and checked again locally.
- `get_car`: availability, price (incl./excl. VAT), first registration, battery capacity and state
  of health, warranty, equipment, tri-state heat pump / tow hitch (fitted, prepared, accessory) /
  360° camera flags with evidence, and the branch address, coordinates and contact.
- `list_branches`: all branches with coordinates, phone and e-mail, by distance or name.
- `available_only` and an `availability` hint per search result.
- Polite fetching: at least 1 s between requests, memory and disk cache, stale copies when the
  site fails, robots.txt-disallowed paths refused.
- 100% line and branch coverage gate, CI, weekly live canary, release workflow.

### Fixed
- A search no longer fails when it reads past the last page.

[Unreleased]: https://github.com/gjoris/vanmossel-mcp/commits/main

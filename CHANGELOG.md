# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.1] - 2026-12-29

### Changed
- CI: every GitHub Action is pinned to a full commit SHA, checkouts don't keep credentials, and the
  release workflow is split into a read-only build job and a publish job that alone may write.

## [1.0.0] - 2026-12-28

### Added
- `search_cars`: brand, model, fuel, price, build year, km, type (used/demo/new) and postcode +
  radius with straight-line distances; every filter is sent to the site and checked again locally.
- `get_car`: availability, price (incl./excl. VAT), first registration, battery capacity and state
  of health, warranty, equipment, tri-state heat pump / tow hitch (fitted, prepared, accessory) /
  360° camera flags with evidence, and the branch address, coordinates and contact.
- `list_branches`: all branches with coordinates, phone and e-mail, by distance or name.
- `available_only` and an `availability` hint per search result.
- `price_incl_vat_eur`: price filters and sorting add 21% VAT to prices shown excl. VAT.
- Battery state of health from the title when the battery section lacks it (`soh_source`).
- `incomplete` note when a search ends before the site's total.
- Polite fetching: at least 1 s between requests, memory and disk cache, stale copies when the
  site fails, robots.txt-disallowed paths refused.
- 100% line and branch coverage gate, CI, weekly live canary, release workflow.

### Fixed
- A search no longer fails when it reads past the last page.
- Nested or deep Nuxt payloads no longer hang the decoder or crash with a recursion error.
- Redirects are only followed to public pages of vanmossel.be.
- Equipment flags: negation words match whole words only; more 360° camera wordings; tow hitch
  wiring, bike carriers and towing weights are classified correctly.
- The local model check matches whole tokens of the model name only.
- The response size limit is enforced while downloading.

[Unreleased]: https://github.com/gjoris/vanmossel-mcp/compare/v1.0.1...HEAD
[1.0.1]: https://github.com/gjoris/vanmossel-mcp/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/gjoris/vanmossel-mcp/releases/tag/v1.0.0

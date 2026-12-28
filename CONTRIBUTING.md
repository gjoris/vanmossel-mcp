# Contributing

Thanks for helping. This project reads a third-party site, so changes should be small, well tested
and gentle on vanmossel.be.

## Setup

```bash
git clone https://github.com/gjoris/vanmossel-mcp.git
cd vanmossel-mcp
uv sync
uv run pytest -q
```

## How we work: TDD and BDD

1. **Describe the behaviour first.** User-visible behaviour of the tools goes into a Gherkin
   scenario in `tests/features/*.feature`. The steps live in `tests/test_features.py` and call the
   tools against the fake site in `tests/fakesite.py`, which serves Nuxt pages built from saved
   records and applies the site's own filters. Parser details and helpers get plain unit tests.
2. **Watch it fail** for the right reason (red), and commit that test on its own (`test: ...`).
3. **Write the least code** that makes it pass (green), then refactor. Commit the code separately
   (`feat: ...` / `fix: ...` / `refactor: ...`).
4. **Keep coverage at 100%.** `pytest` fails below 100% line or branch coverage. Remove dead or
   unreachable code instead of excluding it. No `pragma: no cover`.

The suite is offline. Never let a test reach the real site, and never let one use the real
`~/.cache` (`tests/conftest.py` takes care of that).

### Saved pages

`tests/fixtures/` holds the `__NUXT_DATA__` payloads of real vanmossel.be pages. Treat them as
untrusted data: decode them, never execute them. To refresh one, save the page with a browser
user agent and keep only the `<script id="__NUXT_DATA__">` element.

### Being polite to the site

- At least 1 s between requests (`VANMOSSEL_MIN_INTERVAL_S` cannot go lower), one request at a time.
- Pages are cached in memory and on disk (15 minutes, the branch list 24 hours).
- Only public HTML pages are read. `robots.txt` disallows `/api/`; the fetcher refuses those paths.

### Live checks

`uv run python scripts/smoke_stdio.py` runs the server over stdio against the real site: an EV
search within 50 km of postcode 2590 (about 20 requests), one `get_car` and `list_branches`.
`uv run python scripts/canary.py` is the check the weekly `live canary` workflow runs. Don't run
them in a loop.

## Commits and pull requests

- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): one line,
  lower case, imperative (`fix: treat the redirect past the last page as the end of the list`).
- Keep each commit about one thing. Tests come before the code they cover.
- One issue per pull request, with `Closes #N` in the description. CI must be green.
  Merge with *rebase*, so the test-then-code history stays readable.
- If a change affects users, add it under `## [Unreleased]` in `CHANGELOG.md`.

## Releasing

Releases follow [Semantic Versioning](https://semver.org/). The tag drives the release.

1. On a branch, bump the version with `uv version X.Y.Z`. In `CHANGELOG.md`, rename
   `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`, add a new empty `## [Unreleased]` above it, and
   update the compare links at the bottom. Open a PR (`chore: release X.Y.Z`) and merge it once
   it's green.
2. Tag the merge commit on `main` and push the tag:

   ```bash
   git switch main && git pull --ff-only
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

3. The `release` workflow then:
   - checks that the tag matches `pyproject.toml` and that the changelog has an entry for it
     (`scripts/release_notes.py`), and that the tag is on `main`,
   - runs the full test suite with the coverage gate,
   - builds the sdist and wheel with `uv build`,
   - publishes a GitHub release with those files and the changelog section as notes.

   If any step fails, nothing is published. Delete the tag, fix the problem, and tag again.

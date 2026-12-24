# python-healthcheck

Expose a Flask endpoint that runs dependency checks and returns JSON to
monitoring clients or a self-contained dashboard to browsers.

Frank Stratton created the original Healthcheck library at Runscope.
[Sha (@wangsha)](https://github.com/wangsha) maintains this independent
continuation under the MIT license. Thanks to the original author and all
contributors. The original Runscope copyright is preserved in
[LICENSE.txt](https://github.com/wangsha/healthcheck/blob/master/LICENSE.txt).

## Installation

Use Python 3.10 or newer.

```sh
python -m pip install python-healthcheck
```

The import name remains `healthcheck`. If migrating, replace the old
`healthcheck` dependency with `python-healthcheck` in a clean environment.
Both distributions install the same Python module.

## Quick start

```python
from flask import Flask
from healthcheck import HealthCheck

app = Flask(__name__)
health = HealthCheck(app, "/healthcheck")


def configuration_loaded():
    return bool(app.config.get("SERVICE_NAME")), "Service name configured"


app.config["SERVICE_NAME"] = "orders"
health.add_check(configuration_loaded)
```

Save as `example.py` and run `flask --app example run`. Open
`http://127.0.0.1:5000/healthcheck` or run
`curl -H 'Accept: application/json' http://127.0.0.1:5000/healthcheck`.
For an application factory, create `HealthCheck()` and register it later with
`health.init_app(app, "/healthcheck")`.

Each check returns a boolean and a JSON-serializable value. All checks passing
returns HTTP 200. Any failure or exception returns HTTP 500 by default.
Use distinct function names because the cache uses each function's name.

## Browser dashboard

Existing routes automatically serve the dashboard when the browser prefers
HTML. No registration call is needed. Requests with no Accept header, wildcard
requests, and JSON clients keep their existing response handlers. Custom
HTTP status codes apply to both formats. The HTML renderer uses the original
check results, so keep sensitive data out of checks and protect the route
itself if access is restricted.

Optionally pass an `application` callback to `HealthCheck` for public metadata
such as PROJECT, VERSION, hostname, STAGE, AWS_REGION or custom fields.
For a strict style and script CSP, supply `nonce=` with your per-request nonce callback.
The theme follows the browser by default. Choose Light or Dark to override it for the page.
A Local / UTC switch defaults to the browser’s time zone. Dashboard times use a 12-hour clock with minutes and AM/PM. UTC is retained
in tooltips, JSON, and the HTML fallback when scripting or zone detection is
unavailable. The dashboard remembers theme and time zone choices in localStorage under
`healthcheck.theme` and `healthcheck.timezone` for this origin.
The active filter (`healthcheck.filter`) and the open or closed state of checks,
Application, and Raw JSON (`healthcheck.section.*`) are also saved. Check
preferences use the original checker name and reset when its result changes.
An unavailable filter falls back to All. No check output is saved. If storage is
unavailable, controls still work until reload. No browser settings are sent to the server. No external assets are used. Only include output safe for the
endpoint's audience.

The dashboard puts additional callback fields in a collapsible **Application**
section. Labels are formatted for display. Hover to see the original key.
Nested objects and arrays appear as formatted JSON. The section is hidden
when all fields are already in the header. Only supply public values. The
callback data also appears in full in the JSON response.

### Version discovery

An explicit nonempty `VERSION` from the application callback wins. Otherwise the
dashboard checks the Flask app directory (for a Python package, its parent first)
once per app root. Set `HealthCheck(app, "/healthcheck", version_source=path)` to limit
discovery to a project directory or a single file. Missing versions are omitted.

Use `from healthcheck import discover_version` and `discover_version(path)` for
startup metadata outside the dashboard. The search order is `pyproject.toml`
(project, then Poetry), `setup.cfg` (metadata), `package.json`, `VERSION`,
`VERSION.txt`, `version.txt`, `setup.py`, `_version.py`, `version.py`, and
`__init__.py`. Python files are parsed for literal `setup(version=...)`,
`__version__`, or `VERSION` values without executing code. Missing, malformed,
and dynamic versions are skipped. The helper returns `None` if nothing matches.

## Caching and scheduled checks

The default in-memory cache lasts 27 seconds for successes and 9 seconds
for failures. Set `success_ttl` and `failed_ttl` in seconds. A callable
`cache_handler` can return a mapping of previously saved check results.

For a scheduled refresh, call `health.run_fresh(success_ttl=960)` in an app
context. This runs all checks without reading the existing cache or invoking
HTTP handlers. The caller owns persistence and alerting. Use
`healthcheck.format_results(results.values())` to format a snapshot from
the returned mapping. Summary duration is the sum of checker durations.

## Environment diagnostics

`EnvironmentDump` is optional and independent of the health route. Its default
sections include process environment, configuration, operating system, and
installed packages. Protect this endpoint. Key-based masking cannot guarantee
that all sensitive values are removed. To expose only a custom section, disable
the built-in sections.

```python
from healthcheck import EnvironmentDump

diagnostics = EnvironmentDump(
    app,
    "/environment",
    include_os=False,
    include_python=False,
    include_process=False,
    include_config=False,
)
diagnostics.add_section("application", lambda: {"name": app.name})
```

## Development

Use uv 0.12.x to install the locked development environment and run checks.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest
uv build
```

CI exercises the installed package on Python 3.10 through 3.14. To reproduce
that check locally, run `uv sync --locked --no-editable` followed by
`uv run --no-sync python -I -m pytest --import-mode=importlib`. Both the
source archive and wheel are written to `dist/`. The dashboard template
ships inside the package.

### Optional password for check output

```python
import os
from healthcheck import HealthCheck

health = HealthCheck(
    app, "/healthcheck", details_password=os.environ["HEALTHCHECK_DETAILS_PASSWORD"]
)
```

Alternatively set Flask's `HEALTHCHECK_DETAILS_PASSWORD` before initialization.
Omit both settings to keep existing behavior. Blank and non-string passwords are rejected.

The dashboard accepts the password over HTTPS or on localhost. API clients can
send HTTP Basic credentials with username `healthcheck` and the configured password.
Missing or incorrect credentials preserve the monitoring status code and hide
all check outputs in HTML and JSON. Names, status, timing and application metadata
remain public. Keep sensitive values out of metadata.

Unlocking runs fresh checks for one request without populating the shared cache.
The dashboard does not persist the password. Checks that already redact their own
output can inspect `health.details_authorized` during execution. Scheduled
`run_fresh()` results are redacted by default when protection is enabled.
Trusted server-side jobs can call `run_fresh(include_details=True)` to collect
diagnostics without using the shared cache. Never publish these results or store
them in a public cache. Redact the output on a separate copy before caching.
Use HTTPS, rate-limit requests and exclude Authorization headers from logs.

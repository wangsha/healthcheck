Healthcheck
----------

Healthcheck wraps a Flask app object and adds a way to write simple healthcheck
functions that can be used to monitor your application. It's useful for
asserting that your dependencies are up and running and your application can
respond to HTTP requests. The Healthcheck functions are exposed via a user
defined flask route so you can use an external monitoring application (monit,
nagios, Runscope, etc.) to check the status and uptime of your application.

### Browser dashboard

```python
from flask import Flask
from healthcheck import HealthCheck

app = Flask(__name__)
health = HealthCheck(app, "/healthcheck")
```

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

New in version 1.1: Healthcheck also gives you a simple Flask route to view
information about your application's environment. By default, this includes
data about the operating system, the Python environment, the current process,
and the application config. You can customize which sections are included, or
add your own sections to the output.

## Installing

```
pip install healthcheck

```

## Usage

Here's an example of basic usage:

```python
from flask import Flask
from healthcheck import HealthCheck, EnvironmentDump

app = Flask(__name__)

# wrap the flask app and give a heathcheck url
health = HealthCheck(app, "/healthcheck")
envdump = EnvironmentDump(app, "/environment")

# add your own check function to the healthcheck
def redis_available():
    client = _redis_client()
    info = client.info()
    return True, "redis ok"

health.add_check(redis_available)

# add your own data to the environment dump
def application_data():
	return {"maintainer": "Frank Stratton",
	        "git_repo": "https://github.com/Runscope/healthcheck"}

envdump.add_section("application", application_data)
```

To run all of your check functions, make a request to the healthcheck URL
you specified, like this:

```
curl "http://localhost:5000/healthcheck"
```

And to view the environment data, make a check to the URL you specified for
EnvironmentDump:

```
curl "http://localhost:5000/environment"
```

## The HealthCheck class

### Check Functions

Check functions take no arguments and should return a tuple of (bool, str).
The boolean is whether or not the check passed. The message is any string or
output that should be rendered for this check. Useful for error
messages/debugging.

```python
# add check functions
def addition_works():

	if 1 + 1 == 2:
		return True, "addition works"
	else:
		return False, "the universe is broken"
```

Any exceptions that get thrown by your code will be caught and handled as
errors in the healthcheck:

```python
# add check functions
def throws_exception():
	bad_var = None
	bad_var['explode']

```

Will output:

```json
{
	"status": "failure",
		"results": [
		{
			"output": "'NoneType' object has no attribute '__getitem__'",
			"checker": "throws_exception",
			"passed": false
		}
	]
}
```

Note, all checkers will get run and all failures will be reported. It's
intended that they are all separate checks and if any one fails the
healthcheck overall is failed.

### Caching

In Runscope's infrastructure, the /healthcheck endpoint is hit surprisingly
often. haproxy runs on every server, and each haproxy hits every healthcheck
twice a minute. (So if we have 30 servers in our infrastructure, that's 60
healthchecks per minute to every Flask service.) Plus, monit hits every
healthcheck 6 times a minute. 

To avoid putting too much strain on backend services, health check results can
be cached in process memory. By default, health checks that succeed are cached
for 27 seconds, and failures are cached for 9 seconds. These can be overridden
with the `success_ttl` and `failed_ttl` parameters. If you don't want to use
the cache at all, initialize the Healthcheck object with `success_ttl=None,
failed_ttl=None`.

### Customizing

You can customize the status codes, headers, and output format for success and
failure responses.

## The EnvironmentDump class

### Built-in data sections

By default, EnvironmentDump data includes these 4 sections:

* `os`: information about your operating system.
* `python`: information about your Python executable, Python path, and
installed packages.
* `process`: information about the currently running Python process, including
the PID, command line arguments, and all environment variables.
* `config`: information about your Flask app's configuration, pulled from
`app.config`.

Some of the data is scrubbed to avoid accidentally exposing passwords or access
keys/tokens. Config keys and environment variable names are scanned for `key`,
`token`, or `pass`. If those strings are present in the name of the variable,
the value is not included.

### Disabling built-in data sections

For security reasons, you may want to disable an entire section. You can
disable sections when you instantiate the `EnvironmentDump` object, like this:

```python
envdump = EnvironmentDump(app, "/environment",
                          include_python=False, include_os=False,
                          include_process=False, include_config=False)
```

### Adding custom data sections

You can add a new section to the output by registering a function of your own.
Here's an example of how this would be used:

```python
def application_data():
	return {"maintainer": "Frank Stratton",
	        "git_repo": "https://github.com/Runscope/healthcheck"}

envdump = EnvironmentDump(app, "/environment")
envdump.add_section("application", application_data)
```

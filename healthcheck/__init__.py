import json
import socket
import time
from copy import copy
from datetime import datetime, timezone
from math import ceil

from flask import current_app, has_request_context
from werkzeug.datastructures import Headers

from .environment import EnvironmentDump as EnvironmentDump
from .version import discover_version as discover_version


def basic_exception_handler(_, e):
    return False, str(e)


def format_results(results):
    """Format a snapshot without modifying cached check timestamps."""
    now = time.time()
    checks = [
        {
            "checker": result["checker"],
            "output": result["output"],
            "passed": result["passed"],
            "duration_ms": result.get("duration_ms"),
            "checked_at": _utc_timestamp(result["timestamp"]),
            "expires_in_seconds": max(0, ceil(result["expires"] - now)),
        }
        for result in results
    ]
    durations = [check["duration_ms"] for check in checks]
    checks.sort(key=lambda result: result["passed"])
    failed = [check["checker"] for check in checks if not check["passed"]]
    return {
        "status": "failure" if failed else "success",
        "timestamp": _utc_timestamp(now),
        "summary": {
            "total": len(checks),
            "passed": len(checks) - len(failed),
            "failed": len(failed),
            "total_duration_ms": None if None in durations else round(sum(durations), 3),
        },
        "failed_checks": failed,
        "results": checks,
    }


def _utc_timestamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _json_response(results):
    data = format_results(results)
    data["hostname"] = socket.gethostname()
    return json.dumps(data)


json_success_handler = json_failed_handler = _json_response


def check_reduce(passed, result):
    return passed and result.get("passed")


class HealthCheck:
    def __init__(
        self,
        app=None,
        path=None,
        success_status=200,
        success_headers=None,
        success_handler=json_success_handler,
        success_ttl=27,
        failed_status=500,
        failed_headers=None,
        failed_handler=json_failed_handler,
        failed_ttl=9,
        exception_handler=basic_exception_handler,
        checkers=None,
        log_on_failure=True,
        cache_handler=None,
        application=None,
        nonce=None,
        version_source=None,
        **options,
    ):
        self.application = application
        self.nonce = nonce
        self.version_source = version_source
        self.cache = dict()
        self.cache_handler = cache_handler

        self.success_status = success_status
        self.success_headers = success_headers or {"Content-Type": "application/json"}
        self.success_handler = success_handler
        self.success_ttl = float(success_ttl or 0)

        self.failed_status = failed_status
        self.failed_headers = failed_headers or {"Content-Type": "application/json"}
        self.failed_handler = failed_handler
        self.failed_ttl = float(failed_ttl or 0)

        self.exception_handler = exception_handler

        self.log_on_failure = log_on_failure

        self.options = options
        self.checkers = checkers or []

        if app:
            self.init_app(app, path)

    def init_app(self, app, path):
        if path:
            app.add_url_rule(path, view_func=self.check, **self.options)

    def add_check(self, func):
        self.checkers.append(func)

    def run_fresh(self, success_ttl=None):
        """Run all checks without reading shared cache or invoking HTTP handlers.

        The caller owns the returned cache and any alert state.
        """
        runner = copy(self)
        runner.log_on_failure = False
        if success_ttl is not None:
            runner.success_ttl = float(success_ttl)
        return {check.__name__: runner.run_check(check) for check in self.checkers}

    def json_response(self, results):
        from .dashboard import snapshot

        return current_app.json.dumps(snapshot(self, results), sort_keys=False)

    def check(self, *args, **kwargs):
        results = []
        cache = self.cache_handler() if self.cache_handler else self.cache
        self.cache = cache
        for checker in self.checkers:
            key = checker.__name__
            if key in cache and cache[key].get("expires") >= time.time():
                result = cache[key]
            else:
                result = self.run_check(checker)
                cache[key] = result
            results.append(result)

        results.sort(key=lambda result: result["passed"])
        passed = all(result["passed"] for result in results)

        from .dashboard import render_html, wants_html

        status = self.success_status if passed else self.failed_status
        handler = self.success_handler if passed else self.failed_handler
        configured = self.success_headers if passed else self.failed_headers
        headers = Headers(configured() if callable(configured) else configured)
        if not any("accept" in value.lower().split(", ") for value in headers.getlist("Vary")):
            headers.add("Vary", "Accept")

        if wants_html():
            headers["Content-Type"] = "text/html; charset=utf-8"
            headers["Cache-Control"] = "no-store"
            return render_html(self, results), status, headers

        if handler is _json_response and self.application and has_request_context():
            handler = self.json_response
        if handler == self.json_response:
            headers["Content-Type"] = "application/json"
            headers["Cache-Control"] = "no-store"
        message = handler(results) if handler else ("OK" if passed else "NOT OK")
        return message, status, headers

    def run_check(self, checker):
        start = time.perf_counter()
        try:
            passed, output = checker()
        except Exception as exc:
            current_app.logger.exception(
                "Health check %s raised an exception", checker.__name__
            )
            # Existing exception handlers receive the exception class.
            passed, output = self.exception_handler(checker, type(exc))

        duration_ms = round((time.perf_counter() - start) * 1000, 3)
        if not passed and self.log_on_failure:
            current_app.logger.error(
                "Health check %s failed with output %s", checker.__name__, output
            )

        timestamp = time.time()
        expires = timestamp + (self.success_ttl if passed else self.failed_ttl)
        result = {
            "checker": checker.__name__,
            "output": output,
            "passed": passed,
            "duration_ms": duration_ms,
            "timestamp": timestamp,
            "expire_at": str(datetime.fromtimestamp(expires)),
            "expires": expires,
        }
        return result

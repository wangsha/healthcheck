import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import flask

from healthcheck import EnvironmentDump, HealthCheck


class VersionDiscoveryTest(unittest.TestCase):
    def test_dashboard_release_metadata(self):
        from healthcheck import discover_version
        from healthcheck.dashboard import enable_dashboard

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, text in [
                ("pyproject.toml", '[project]\nversion = "1.2.3" # release'),
                ("pyproject.toml", '[tool.poetry]\nversion = "1.2.3"'),
                ("package.json", '{"version":"1.2.3"}'),
                ("setup.cfg", "[metadata]\nversion = 1.2.3"),
                ("VERSION", "1.2.3\n"),
                ("version.txt", "1.2.3"),
                ("setup.py", 'raise RuntimeError()\nsetup(version="1.2.3")'),
                ("__init__.py", '__version__ = "1.2.3"'),
            ]:
                with self.subTest(name=name):
                    (root / name).write_text(text)
                    self.assertEqual(discover_version(root), "1.2.3")
                    (root / name).unlink()

            (root / "pyproject.toml").write_text("[broken")
            self.assertIsNone(discover_version(root))
            (root / "VERSION").write_text("2.0.0")
            app = flask.Flask(__name__, root_path=tmp)
            hc = HealthCheck(app, "/h", application=lambda: {"PROJECT": "Orders"})
            client = app.test_client()
            self.assertEqual(client.get("/h").json["application"]["VERSION"], "2.0.0")
            page = client.get("/h", headers={"Accept": "text/html"}).data
            self.assertIn(b"v2.0.0", page)
            self.assertNotIn(b'data-section="application"', page)
            enable_dashboard(hc, application=lambda: {"VERSION": "3.0.0"})
            self.assertEqual(client.get("/h").json["application"]["VERSION"], "3.0.0")


class BasicHealthCheckTest(unittest.TestCase):
    def setUp(self):
        self.path = "/h"
        self.app = flask.Flask(__name__)
        self.hc = self._hc()
        self.client = self.app.test_client()

    def _hc(self):
        return HealthCheck(self.app, self.path)

    def test_basic_check(self):
        response = self.client.get(self.path)
        self.assertEqual(200, response.status_code)
        data = flask.json.loads(response.data)
        self.assertEqual(
            data["summary"], {"total": 0, "passed": 0, "failed": 0, "total_duration_ms": 0}
        )
        self.assertEqual(data["failed_checks"], [])
        self.assertIn("hostname", data)
        html = self.client.get(self.path, headers={"Accept": "text/html, */*;q=0.8"})
        self.assertEqual(html.status_code, 200)
        self.assertEqual(html.mimetype, "text/html")
        self.assertIn(b"Service health", html.data)
        self.assertIn("Accept", html.vary)
        self.assertEqual(
            self.client.get(self.path, headers={"Accept": "*/*"}).mimetype, "application/json"
        )

    def test_failing_check(self):
        def fail_check():
            return False, "FAIL"

        def healthy():
            return True, "OK"

        self.hc.add_check(healthy)
        self.hc.add_check(fail_check)
        response = self.client.get(self.path)
        self.assertEqual(500, response.status_code)
        data = flask.json.loads(response.data)
        self.assertEqual(list(data)[:2], ["status", "timestamp"])
        self.assertEqual([r["checker"] for r in data["results"]], ["fail_check", "healthy"])
        total = round(sum(item["duration_ms"] for item in data["results"]), 3)
        self.assertEqual(
            data["summary"], {"total_duration_ms": total, "total": 2, "passed": 1, "failed": 1}
        )
        self.assertEqual(data["failed_checks"], ["fail_check"])
        for result in data["results"]:
            self.assertGreaterEqual(result["duration_ms"], 0)
            self.assertEqual(
                result["duration_ms"], self.hc.cache[result["checker"]]["duration_ms"]
            )
        self.assertTrue(data["timestamp"].endswith("Z"))
        self.assertTrue(data["results"][0]["checked_at"].endswith("Z"))
        self.assertIn("expires_in_seconds", data["results"][0])
        self.assertIn("timestamp", self.hc.cache["fail_check"])
        self.hc.failed_handler = lambda results: '{"custom":true}'
        self.assertEqual(self.client.get(self.path).json, {"custom": True})
        page = self.client.get(self.path, headers={"Accept": "text/html"})
        self.assertEqual(page.status_code, 500)
        self.assertIn(b"Service health", page.data)
        from healthcheck.dashboard import enable_dashboard

        metadata = {
            "PROJECT": "Orders & Co",
            "VERSION": "2.0.0",
            "STAGE": "test",
            "AWS_REGION": "region",
            "hostname": "localhost",
            "GIT_COMMIT": "abc123",
            "buildId": 0,
            "runtime": {"targets": ["<script>bad()</script>", False]},
        }
        enable_dashboard(self.hc, application=lambda: metadata, nonce=lambda: "test-nonce")
        html = self.client.get(self.path, headers={"Accept": "text/html"})
        self.assertEqual(html.status_code, 500)
        self.assertEqual(html.mimetype, "text/html")
        self.assertIn(b"Orders &amp; Co", html.data)
        self.assertIn(b"Git commit</dt><dd>abc123</dd>", html.data)
        self.assertIn(b"Build ID</dt><dd>0</dd>", html.data)
        self.assertIn(b"&lt;script&gt;bad()&lt;/script&gt;", html.data)
        self.assertNotIn(b"<script>", html.data)
        self.assertIn(b'<script nonce="test-nonce">', html.data)
        self.assertIn(b"Checked UTC", html.data)
        self.assertIn(b'name="zone" value="local" checked', html.data)
        self.assertRegex(html.data, rb">[0-9]{1,2}:[0-9]{2} (AM|PM)</time>")
        self.assertIn(b"Intl.DateTimeFormat", html.data)
        self.assertTrue(self.client.get(self.path).json["timestamp"].endswith("Z"))
        self.assertEqual(html.data.count(b"<dt "), 3)
        self.assertEqual(self.client.get(self.path).json["application"], metadata)
        self.assertIn(b'title="fail_check">Fail</span>', html.data)
        self.assertEqual(self.client.get(self.path).json["failed_checks"], ["fail_check"])
        self.assertIn(b"Raw JSON", html.data)
        self.assertEqual(
            self.client.get(self.path, headers={"Accept": "*/*"}).mimetype, "application/json"
        )
        self.hc.cache_handler = lambda: self.fail("unexpected cache read")
        fresh = self.hc.run_fresh(success_ttl=960)
        self.assertIsNot(fresh["healthy"], self.hc.cache["healthy"])
        self.assertEqual(fresh["healthy"]["expires"] - fresh["healthy"]["timestamp"], 960)
        self.assertFalse(fresh["fail_check"]["passed"])


class BasicEnvironmentDumpTest(unittest.TestCase):
    def setUp(self):
        self.path = "/e"
        self.app = flask.Flask(__name__)
        self.hc = self._hc()
        self.client = self.app.test_client()

    def _hc(self):
        return EnvironmentDump(self.app, self.path)

    def test_basic_check(self):
        def test_ok():
            return "OK"

        self.app.config["CLIENT_SECRET"] = "sensitive"
        self.hc.add_section("test_func", test_ok)

        response = self.client.get(self.path)
        self.assertEqual(200, response.status_code)
        jr = flask.json.loads(response.data)
        self.assertEqual("OK", jr["test_func"])
        self.assertIn("flask", {name.lower() for name in jr["python"]["packages"]})
        self.assertEqual(jr["config"]["CLIENT_SECRET"], "********")


class LazyHealthCheckTest(BasicHealthCheckTest):
    def setUp(self):
        super().setUp()
        self.hc.init_app(self.app, self.path)

    def _hc(self):
        return HealthCheck()


class LazyEnvironmentDumpTest(BasicEnvironmentDumpTest):
    def setUp(self):
        super().setUp()
        self.hc.init_app(self.app, self.path)

    def _hc(self):
        return EnvironmentDump()


if __name__ == "__main__":
    unittest.main()


class DetailsPasswordTest(unittest.TestCase):
    def test_private_output_is_request_scoped(self):
        app = flask.Flask(__name__)
        password = "fixture:é"
        app.config["HEALTHCHECK_DETAILS_PASSWORD"] = password
        health = HealthCheck(app, "/healthcheck")
        calls = []

        def dependency():
            calls.append(health.details_authorized)
            return False, "private diagnostic"

        health.add_check(dependency)
        client = app.test_client()
        with self.assertLogs(app.logger, "ERROR") as logs:
            for accept in ("application/json", "text/html"):
                for supplied in (None, "wrong", password, None):
                    unlocked = supplied == password
                    response = client.get(
                        "/healthcheck",
                        headers={"Accept": accept},
                        auth=("healthcheck", supplied) if supplied else None,
                    )
                    self.assertEqual(response.status_code, 500)
                    self.assertEqual(b"private diagnostic" in response.data, unlocked)
                    self.assertTrue(response.cache_control.no_store)
                    self.assertIn("Authorization", response.vary)
                    self.assertFalse(health.details_authorized)
                    if accept == "text/html":
                        marker = b'id="lock-details"' if unlocked else b'id="unlock-details"'
                        self.assertIn(marker, response.data)
        self.assertEqual(calls, [False, True, True])
        self.assertNotIn("private diagnostic", str(logs.output))
        self.assertEqual(health.run_fresh()["dependency"]["output"], "Password required")

        private = health.run_fresh(include_details=True)
        self.assertTrue(calls[-1])
        self.assertFalse(health.details_authorized)
        self.assertEqual(private["dependency"]["output"], "private diagnostic")
        self.assertEqual(health.cache["dependency"]["output"], "Password required")
        self.assertNotIn(b"private diagnostic", client.get("/healthcheck").data)

        def broken():
            raise RuntimeError("private exception")

        health.add_check(broken)
        diagnostic = health.run_fresh(include_details=True)
        self.assertEqual(diagnostic["broken"]["output"], "RuntimeError: private exception")
        self.assertNotIn(b"private exception", client.get("/healthcheck").data)

    def test_optional_password(self):
        app = flask.Flask(__name__)
        for invalid in ("", "  ", 42):
            with self.assertRaises(ValueError):
                HealthCheck(details_password=invalid)
        for path, password in (("/public", None), ("/protected", "example")):
            health = HealthCheck(app, path, endpoint=path[1:], details_password=password)
            health.add_check(lambda: (True, "diagnostic"))
        client = app.test_client()
        self.assertIn(b"diagnostic", client.get("/public").data)
        self.assertNotIn(b"diagnostic", client.get("/protected").data)

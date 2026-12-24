"""Optional diagnostic sections for protected Flask endpoints."""

import json
import os
import platform
import sys
from importlib.metadata import distributions

from flask import current_app


class EnvironmentDump:
    def __init__(
        self,
        app=None,
        path=None,
        include_os=True,
        include_python=True,
        include_config=True,
        include_process=True,
        **options,
    ):
        self.functions = {}
        if include_os:
            self.functions["os"] = self.get_os
        if include_python:
            self.functions["python"] = self.get_python
        if include_config:
            self.functions["config"] = self.get_config
        if include_process:
            self.functions["process"] = self.get_process

        self.options = options
        if app:
            self.init_app(app, path)

    def init_app(self, app, path):
        if path:
            app.add_url_rule(path, view_func=self.dump_environment, **self.options)

    def add_section(self, name, func):
        if name in self.functions:
            raise Exception(f'The name "{name}" is already taken.')
        self.functions[name] = func

    def dump_environment(self):
        data = {}
        for name, func in self.functions.items():
            data[name] = func()

        return json.dumps(data), 200, {"Content-Type": "application/json"}

    def get_os(self):
        return {"platform": sys.platform, "name": os.name, "uname": platform.uname()}

    def get_config(self):
        return self.safe_dump(current_app.config)

    def get_python(self):
        """List installed distributions without importing pip or package code."""
        return {"packages": {dist.name: dist.version for dist in distributions() if dist.name}}

    def get_login(self):
        # Based on https://github.com/gitpython-developers/GitPython/pull/43/
        # Fix for 'Inappopropirate ioctl for device' on posix systems.
        if os.name == "posix":
            import pwd

            username = pwd.getpwuid(os.geteuid()).pw_name
        else:
            username = os.environ.get("USER", os.environ.get("USERNAME", "UNKNOWN"))
            if username == "UNKNOWN" and hasattr(os, "getlogin"):
                username = os.getlogin()
        return username

    def get_process(self):
        return {
            "argv": sys.argv,
            "cwd": os.getcwd(),
            "user": self.get_login(),
            "pid": os.getpid(),
            "environ": self.safe_dump(os.environ),
        }

    def safe_dump(self, dictionary):
        result = {}
        for key, value in dictionary.items():
            if any(
                part in key.lower() for part in ("key", "token", "pass", "secret", "credential")
            ):
                # Try to avoid listing passwords and access tokens or keys in the output
                result[key] = "********"
            else:
                try:
                    json.dumps(value)
                    result[key] = value
                except TypeError:
                    pass
        return result

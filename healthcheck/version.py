"""Read static release metadata without importing the application."""

import ast
import configparser
import json
import re
from pathlib import Path

try:
    import tomllib
except ImportError:
    import tomli as tomllib


_FILES = (
    "pyproject.toml",
    "setup.cfg",
    "package.json",
    "VERSION",
    "VERSION.txt",
    "version.txt",
    "setup.py",
    "_version.py",
    "version.py",
    "__init__.py",
)


def _python_version(text, setup):
    for node in ast.parse(text).body:
        if setup and isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            call = node.value
            if (
                getattr(call.func, "id", None) == "setup"
                or getattr(call.func, "attr", None) == "setup"
            ):
                for arg in call.keywords:
                    if arg.arg == "version" and isinstance(arg.value, ast.Constant):
                        return arg.value.value
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(
            node.value, ast.Constant
        ):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(
                isinstance(t, ast.Name) and t.id in ("__version__", "VERSION")
                for t in targets
            ):
                return node.value.value


def _read(path):
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix == ".toml":
        doc = tomllib.loads(text)
        return doc.get("project", {}).get("version") or doc.get("tool", {}).get(
            "poetry", {}
        ).get("version")
    if path.suffix == ".json":
        return json.loads(text).get("version")
    if path.name == "setup.cfg":
        cfg = configparser.ConfigParser(
            interpolation=None, inline_comment_prefixes=("#", ";")
        )
        cfg.read_string(text)
        return cfg.get("metadata", "version", fallback=None)
    if path.suffix == ".py":
        return _python_version(text, path.name == "setup.py")
    if path.name in _FILES or path.suffix == ".txt":
        return text.strip()


def discover_version(source):
    """Read a version file or search a directory, returning None if unavailable."""
    path = Path(source)
    candidates = (path / name for name in _FILES) if path.is_dir() else (path,)
    for candidate in candidates:
        try:
            value = _read(candidate)
        except OSError, ValueError, SyntaxError, AttributeError, configparser.Error:
            continue
        if isinstance(value, str) and re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9._+!-]*", value.strip()
        ):
            return value.strip()
    return None

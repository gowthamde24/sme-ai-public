"""Installs the exact Python packages of uv.lock with plain pip: the image (deploy/Dockerfile.api) and CI use only this. How to raise a version: docs/runbooks/python-packages.md

  python install_locked.py [extra ...]                  the service and its packages, plus the named extras of pyproject.toml
  python install_locked.py --editable dev               the same for CI and a developer: the code stays where it is
  python install_locked.py --packages-only pdf          only the packages, not the service
  python install_locked.py --only jsonschema            only this package and what it needs

pip gets every package with its exact version and hashes: one that the lock does not have, another version or a file with another content stops the installation. Only ready-made wheels are taken, so no foreign build
script runs. Standard library only: nothing has to be installed first."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SERVICE = "ai-api"
Package = dict[str, Any]


def read(text: str) -> dict[str, Package]:
    packages: dict[str, Package] = {}
    for package in tomllib.loads(text)["package"]:
        if package["name"] in packages:
            raise SystemExit(f"uv.lock has two versions of {package['name']}: keep one (see [tool.uv] environments in pyproject.toml)")
        packages[package["name"]] = package
    return packages


def needed(packages: dict[str, Package], first: list[dict[str, Any]]) -> list[str]:
    """The names of `first` and of everything they need. The lock is for our systems only ([tool.uv] environments), so its conditions are not looked at again; pip complains if something is missing."""
    names: dict[str, None] = {}
    done: set[tuple[str, str]] = set()
    todo = list(first)
    while todo:
        entry = todo.pop()
        package = packages.get(entry["name"])
        if package is None:
            raise SystemExit(f"uv.lock does not have {entry['name']}: run `uv lock` in services/ai-api")
        names[entry["name"]] = None
        for part in ("", *entry.get("extra", [])):
            if (entry["name"], part) not in done:
                done.add((entry["name"], part))
                todo += package.get("optional-dependencies", {}).get(part, []) if part else package.get("dependencies", [])
    return sorted(names)


def line(package: Package) -> str:
    files = [*package.get("wheels", []), *([package["sdist"]] if "sdist" in package else [])]
    return f"{package['name']}=={package['version']} " + " ".join(f"--hash={f['hash']}" for f in files)


def pip(*args: str, path: str | None = None) -> None:
    env = dict(os.environ)
    if path:
        env["PYTHONPATH"] = os.pathsep.join(p for p in (path, env.get("PYTHONPATH")) if p)
    done = subprocess.run([sys.executable, "-m", "pip", "install", *args], env=env, check=False)  # noqa: S603
    if done.returncode:
        raise SystemExit(done.returncode)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Install the packages of uv.lock with pip")
    parser.add_argument("extras", nargs="*")
    parser.add_argument("--editable", action="store_true")
    parser.add_argument("--packages-only", action="store_true")
    parser.add_argument("--only", metavar="PACKAGE")
    args = parser.parse_args(argv)
    packages = read((HERE / "uv.lock").read_text(encoding="utf-8"))
    service = packages[SERVICE]
    extras = service["optional-dependencies"]
    if unknown := [e for e in args.extras if e not in extras]:
        raise SystemExit(f"no such extra: {', '.join(unknown)} (there are {', '.join(sorted(extras))})")
    with tempfile.TemporaryDirectory() as tmp:

        def install(first: list[dict[str, Any]], *more: str) -> None:
            exact = Path(tmp) / "requirements.txt"
            exact.write_text("\n".join(line(packages[name]) for name in needed(packages, first)) + "\n", encoding="utf-8")
            pip("--require-hashes", "--only-binary", ":all:", "-r", str(exact), *more)

        install([{"name": args.only}] if args.only else [*service["dependencies"], *(d for e in args.extras for d in extras[e])])
        if args.only or args.packages_only:
            return
        # the service itself is built with the setuptools of the lock, from a folder that is gone afterwards: it is not part of the image
        build = str(Path(tmp) / "build")
        install(service["dev-dependencies"]["build"], "--quiet", "--target", build)
        pip("--no-deps", "--no-build-isolation", *(["-e"] if args.editable else []), str(HERE), path=build)


if __name__ == "__main__":
    main()

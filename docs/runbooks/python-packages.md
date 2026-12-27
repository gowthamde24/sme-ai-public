# Python packages: exact versions, and how to raise one

`services/ai-api/pyproject.toml` says which versions are **allowed** (ranges). `services/ai-api/uv.lock` says which version is **installed**: the exact number and the hash of every package, also of those that our packages bring along, for the image (API and worker) and for CI. Nothing else is installed: a new release on PyPI changes nothing here until somebody raises it on purpose.

`services/ai-api/install_locked.py` gives the versions and hashes of the lock to plain pip. The image (`deploy/Dockerfile.api`) and all CI jobs use it; a test (`tests/test_install_locked.py`) refuses a plain `pip install` there. A file with another content, or a package that the lock does not have, stops the installation.

## Raise versions
You need `uv` (`brew install uv`, or `python services/ai-api/install_locked.py --only uv` in a virtual environment). In `services/ai-api`:

| What | Command |
|---|---|
| one package | `uv lock --upgrade-package fastapi` (only inside its range in `pyproject.toml`: FastAPI is held below 0.169 there) |
| everything inside the ranges | `uv lock --upgrade` |
| a new package, or another range | edit `pyproject.toml`, then `uv lock` (it leaves all others where they are) |
| only look whether the two files fit | `uv lock --check` (CI does this in `api-static`) |

1. Look at `git diff uv.lock`: only what you meant should have moved.
2. Commit both files in a pull request of their own. A change of `uv.lock` runs all API and database tests.
3. After the merge, staging gets the new image first. Never raise versions in the middle of a release.

Dependabot opens such pull requests every Monday; a security release is a pull request like any other.

## On your own machine
`make install`, or in an existing virtual environment `python services/ai-api/install_locked.py --editable dev`. It installs the versions of the lock; packages the lock does not know stay.

## Not covered
* The lock is made for Python 3.12 (image) and 3.13 (CI), Linux and macOS. For another Python version change `[tool.uv] environments` in `pyproject.toml`, then `uv lock`.
* Python itself and pip come with the base image `python:3.12-slim` and with GitHub's `setup-python`; Debian's packages (ffmpeg, Tesseract, fonts) come from its mirror at build time.

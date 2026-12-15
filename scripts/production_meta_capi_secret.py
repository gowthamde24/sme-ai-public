# ruff: noqa: E501
"""Put the Meta Conversions API access token into Secret Manager for the PRODUCTION project. It changes NO setting and sends NO event.

Run it yourself, in your own terminal (in Claude Code: `! python3 -I scripts/production_meta_capi_secret.py --i-know-this-writes-production-secrets --project stack19-production`). Needs `gcloud auth login` as the project owner.
The token is typed at a HIDDEN prompt (twice): it never appears in the output, a file, the shell history or a log; it goes to `gcloud secrets ... --data-file=-` on standard input only.

Before: in Meta Business settings (business.facebook.com/settings): Users > System users > Add (a name like "stack19-conversions", role Admin or Employee) > Add assets > Datasets > pick the dataset and give it "Manage dataset" > Generate token
(choose the app you use, tick `ads_management`, no expiry) > copy it.

What it does (stops at the first problem, prints no value):
  1. refuses unless the flag is given and the project is stack19-production;
  2. asks for the token (must look like a Meta token: starts with `EA`, letters and digits only, typed twice);
  3. writes `sme-meta-capi-token` (creates it, replicated in asia-south1, or adds a new version);
  4. checks, read-only and WITHOUT reading the value, that the secret has an enabled version and prints its NAME, the version number and the last 4 characters of the token;
  5. prints the next step: the read grant for the API's service account (an IAM change: printed, not run).
Rotating: run it again (a new version; disable the old one after a deploy took the new one)."""

from __future__ import annotations

import argparse
import getpass
import re
import subprocess
import sys

PRODUCTION_PROJECT = "stack19-production"
REGION = "asia-south1"
ENTRY = "sme-meta-capi-token"   # the NAME of a Secret Manager entry (a label, not a value)
TOKEN = re.compile(r"^EA[A-Za-z0-9]{40,400}$")


class RegisterError(Exception):
    """A readable failure. Messages never contain a secret or gcloud's output."""


def gcloud(args: list[str], *, stdin: str | None = None) -> tuple[int, str]:
    done = subprocess.run(["gcloud", *args], input=stdin, capture_output=True, text=True, check=False)  # noqa: S603, S607
    return done.returncode, done.stdout.strip()


def write_secret(project: str, value: str) -> None:
    if gcloud(["secrets", "describe", ENTRY, "--project", project, "--format=value(name)"])[0] == 0:
        if gcloud(["secrets", "versions", "add", ENTRY, "--project", project, "--data-file=-"], stdin=value)[0] != 0:
            raise RegisterError(f"Could not add a version to {ENTRY}.")
        return
    code, _ = gcloud(["secrets", "create", ENTRY, "--project", project, "--replication-policy=user-managed", f"--locations={REGION}", "--labels=app=stack19,kind=meta-capi", "--data-file=-"], stdin=value)
    if code != 0:
        raise RegisterError(f"Could not create {ENTRY} (is the Secret Manager API on, and are you signed in to gcloud as the owner?).")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="")
    ap.add_argument("--i-know-this-writes-production-secrets", action="store_true")
    a = ap.parse_args()
    if not a.i_know_this_writes_production_secrets or a.project != PRODUCTION_PROJECT:
        print(f"refused: pass --i-know-this-writes-production-secrets and --project {PRODUCTION_PROJECT}")
        return 2
    try:
        first = re.sub(r"\s+", "", getpass.getpass("Meta access token (hidden): "))
        if not TOKEN.fullmatch(first):
            raise RegisterError(f"That does not look like a Meta access token (length {len(first)}, starts with EA: {'yes' if first.startswith('EA') else 'no'}). Nothing was written.")
        if re.sub(r"\s+", "", getpass.getpass("Again, to be sure (hidden): ")) != first:
            raise RegisterError("The two entries differ. Nothing was written.")
        write_secret(a.project, first)
        code, out = gcloud(["secrets", "versions", "list", ENTRY, "--project", a.project, "--filter=state=ENABLED", "--sort-by=~name", "--limit=1", "--format=value(name)"])
        version = out.splitlines()[0].rsplit("/", 1)[-1] if code == 0 and out else None
        if version is None:
            raise RegisterError("The secret has no enabled version after writing.")
        print(f"OK: {ENTRY} version {version}, {len(first)} characters stored (the token is never shown)")
        print(f"Next (printed, not run): gcloud secrets add-iam-policy-binding {ENTRY} --project {a.project} --member serviceAccount:sme-api-run@{a.project}.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor")
        return 0
    except RegisterError as err:
        print(f"FAILED: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

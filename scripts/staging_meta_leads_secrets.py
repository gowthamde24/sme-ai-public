# ruff: noqa: E501
"""Put the SEPARATE Meta development app's App Secret and the webhook verify token (Connect with Facebook for lead ads; docs/contracts/meta-lead-ads.md) into Secret Manager, for the STAGING project.

Run it yourself, in your own terminal (in Claude Code: `! python3 -I scripts/staging_meta_leads_secrets.py --i-know-this-writes-staging-secrets --project project-2757c07e-37d2-4167-88f`).
Both values are typed at HIDDEN prompts: they never appear in the output, a file, the shell history or the chat, and this script never stores them. Each goes to `gcloud secrets ... --data-file=-` on standard input only.

Before: in the NEW development app (never the app under review): App settings > Basic shows the App Secret (press Show). The verify token is a word YOU invent (16 to 64 letters, digits, - or _); you type the same one into the
app's Webhooks screen later. Never use the WhatsApp app's values: the API refuses to start when they are the same.

What it does (stops at the first problem, prints no value):
  1. refuses unless the flag is given and the project is the staging one;
  2. asks for the App Secret (hidden, 32 hex characters, typed twice) and the verify token (hidden, typed twice);
  3. writes `sme-meta-leads-app-secret` and `sme-meta-leads-verify-token` (creates each, replicated in asia-south1, or adds a new version);
  4. prints the permission commands (reading these two, and the per-business Page tokens): an IAM change is the owner's own, so it is printed, not run.
"""

from __future__ import annotations

import argparse
import getpass
import re
import subprocess
import sys
from collections.abc import Callable

STAGING_PROJECT = "project-2757c07e-37d2-4167-88f"
REGION = "asia-south1"
APP_ENTRY = "sme-meta-leads-app-secret"       # the NAME of a Secret Manager entry (a label, not a value)
VERIFY_ENTRY = "sme-meta-leads-verify-token"  # the NAME of a Secret Manager entry (a label, not a value)
_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_WORD = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class RegisterError(Exception):
    """A readable failure. Messages never contain a value or gcloud's output."""


def valid_app_value(value: str) -> bool:
    return bool(_HEX32.fullmatch(value))


def valid_word(value: str) -> bool:
    return bool(_WORD.fullmatch(value))


def gcloud(args: list[str], *, stdin: str | None = None) -> int:
    """Run gcloud; its output is swallowed."""
    return subprocess.run(["gcloud", *args], input=stdin, capture_output=True, text=True, check=False).returncode  # noqa: S603, S607


def write_entry(project: str, name: str, value: str) -> str:
    """Create the entry with this first version, or add a version. The value travels on stdin only. Answers a fixed word."""
    if gcloud(["secrets", "describe", name, "--project", project, "--format=value(name)"]) == 0:
        if gcloud(["secrets", "versions", "add", name, "--project", project, "--data-file=-"], stdin=value) != 0:
            raise RegisterError(f"Could not add a version to {name}.")
        return "new version"
    if gcloud(["secrets", "create", name, "--project", project, "--replication-policy=user-managed", f"--locations={REGION}", "--labels=app=stack19,kind=meta-lead-ads", "--data-file=-"], stdin=value) != 0:
        raise RegisterError(f"Could not create {name} (is the Secret Manager API on, and are you signed in to gcloud as the owner?).")
    return "created"


def ask(prompt: str, check: Callable[[str], bool]) -> str:
    for _ in range(3):
        first = getpass.getpass(prompt).strip()
        if not check(first):
            print("That does not look right. Try again (nothing was shown or saved).")
            continue
        if getpass.getpass("Type it once more (hidden): ").strip() != first:
            print("The two did not match. Try again.")
            continue
        return first
    raise RegisterError("Three tries; stopping. Nothing was written.")


def next_steps(project: str) -> str:
    grants = "\n".join(f"  gcloud secrets add-iam-policy-binding {entry} --project {project} --member serviceAccount:{account}@{project}.iam.gserviceaccount.com --role roles/secretmanager.secretAccessor"
                       for account in ("sme-api-run", "sme-worker-run") for entry in (APP_ENTRY, VERIFY_ENTRY))
    return f"""
Next (nothing below was run; an IAM change runs only after the owner's OK for these exact commands):
{grants}
The API and the worker also need to create, read and delete each business's Page token in the workspace-secrets store: C1 checks what they already may do there and, if a grant is missing, shows that command too.
Then send C1 the App ID and the Login configuration ID (not secrets). C1 switches the connection on for staging and says when to set up the webhook.
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--i-know-this-writes-staging-secrets", action="store_true")
    ap.add_argument("--project", required=True)
    args = ap.parse_args(argv)
    try:
        if not args.i_know_this_writes_staging_secrets:
            raise RegisterError("Refusing to run: pass --i-know-this-writes-staging-secrets. This writes two secrets into the STAGING Google Cloud project.")
        if args.project != STAGING_PROJECT:
            raise RegisterError("Refusing to run: --project is not the staging project.")
        app_value = ask("Paste the development app's App Secret (hidden): ", valid_app_value)
        word = ask("Type the verify token you invented (hidden): ", valid_word)
        first = write_entry(args.project, APP_ENTRY, app_value)
        second = write_entry(args.project, VERIFY_ENTRY, word)
        del app_value, word
        print(f"first entry: {first}")   # fixed words only: no value is ever printed
        print(f"second entry: {second}")
        print(next_steps(args.project))
        return 0
    except RegisterError as exc:
        print(f"meta-leads-secrets: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Nothing more was written.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())

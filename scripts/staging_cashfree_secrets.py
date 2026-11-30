# ruff: noqa: E501
"""Put the Cashfree TEST keys into Secret Manager for the STAGING project and switch the staging declared settings to Cashfree (owner, 27 Nov 2026).

Run it yourself, in your own terminal (in Claude Code: `! python3 -I scripts/staging_cashfree_secrets.py --i-know-this-writes-staging-secrets --project project-2757c07e-37d2-4167-88f`).
The secret key (and the webhook secret, if Cashfree gave you a separate one) are typed at HIDDEN prompts: they never appear in the output, a file, the shell history or the chat, and this script never stores them;
each goes to `gcloud secrets ... --data-file=-` on standard input only. The app id is not a secret: it is typed visibly and written into the declared settings file as a plain setting.

Before: in Cashfree's TEST (sandbox) dashboard > Developers > API Keys: the App ID and the Secret Key (`cfsk_ma_test_...`). Then the six dashboard steps at the top of docs/contracts/billing-cashfree.md.

What it does (stops at the first problem, prints no value):
  1. refuses unless the flag is given and the project is the staging one;
  2. asks for the App ID (visible), the Secret Key (hidden, must start with `cfsk_ma_test_`: a production key is refused here, typed twice) and, optionally, the webhook secret (hidden, Enter to skip);
  3. writes `sme-cashfree-secret-key` (and `sme-cashfree-webhook-secret`) (creates each secret, replicated in asia-south1, or adds a new version when it exists);
  4. only then edits deploy/settings/staging/api.env (BILLING_PROVIDER=cashfree, CASHFREE_APP_ID=<the id>) and api.secrets (CASHFREE_SECRET_KEY, CASHFREE_WEBHOOK_SECRET names), so a deploy never declares a secret that is not there;
  5. prints the NEXT steps (the read grant for the API's service account is an IAM change: printed, not run).
Rotating: run it again (a new version; disable the old one in the console after the deploy took the new one)."""

from __future__ import annotations

import argparse
import getpass
import re
import subprocess
import sys
from pathlib import Path

STAGING_PROJECT = "project-2757c07e-37d2-4167-88f"
REGION = "asia-south1"
KEY_ENTRY = "sme-cashfree-secret-key"   # the NAME of a Secret Manager entry (a label, not a value)
HOOK_ENTRY = "sme-cashfree-webhook-secret"   # the NAME of a Secret Manager entry (a label, not a value)
APP_ID = re.compile(r"^[A-Za-z0-9]{6,60}$")
SECRET_KEY = re.compile(r"^cfsk_ma_test_[A-Za-z0-9]{8,200}$")
WEBHOOK_SECRET = re.compile(r"^\S{8,200}$")
ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "deploy" / "settings" / "staging" / "api.env"
SECRETS_FILE = ROOT / "deploy" / "settings" / "staging" / "api.secrets"


class RegisterError(Exception):
    """A readable failure. Messages never contain a secret or gcloud's output."""


def gcloud(args: list[str], *, stdin: str | None = None) -> int:
    done = subprocess.run(["gcloud", *args], input=stdin, capture_output=True, text=True, check=False)  # noqa: S603, S607
    return done.returncode


def has_entry(project: str, name: str) -> bool:
    return gcloud(["secrets", "describe", name, "--project", project, "--format=value(name)"]) == 0


def write_secret(project: str, name: str, value: str) -> None:
    """Create the entry with this first version, or add a version to the existing one. The value travels on stdin only."""
    if has_entry(project, name):
        if gcloud(["secrets", "versions", "add", name, "--project", project, "--data-file=-"], stdin=value) != 0:
            raise RegisterError(f"Could not add a version to {name}.")
        return
    if gcloud(["secrets", "create", name, "--project", project, "--replication-policy=user-managed", f"--locations={REGION}", "--labels=app=stack19,kind=cashfree-billing", "--data-file=-"], stdin=value) != 0:
        raise RegisterError(f"Could not create {name} (is the Secret Manager API on, and are you signed in to gcloud as the owner?).")


def ask(prompt: str, pattern: re.Pattern[str], *, hidden: bool, twice: bool = False, optional: bool = False) -> str:
    for _ in range(3):
        first = (getpass.getpass(prompt) if hidden else input(prompt)).strip()
        if optional and not first:
            return ""
        if not pattern.fullmatch(first):
            print("That does not look right. Try again (nothing was saved).")
            continue
        if twice and getpass.getpass("Type it once more (hidden): ").strip() != first:
            print("The two did not match. Try again.")
            continue
        return first
    raise RegisterError("Three tries; stopping. Nothing was written.")


def set_line(path: Path, key: str, value: str) -> None:
    """Add `KEY=value` to a declared file, or replace the line that has the key (the file stays as it was otherwise)."""
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
    new = f"{key}={value}"
    for i, line in enumerate(lines):
        if line.startswith(f"{key}="):
            lines[i] = new
            break
    else:
        lines.append(new)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def declare(app_id: str, with_webhook_secret: bool, env_file: Path = ENV_FILE, secrets_file: Path = SECRETS_FILE) -> None:
    set_line(env_file, "BILLING_PROVIDER", "cashfree")
    set_line(env_file, "CASHFREE_APP_ID", app_id)
    set_line(secrets_file, "CASHFREE_SECRET_KEY", KEY_ENTRY)
    if with_webhook_secret:
        set_line(secrets_file, "CASHFREE_WEBHOOK_SECRET", HOOK_ENTRY)


def next_steps(project: str, with_webhook_secret: bool) -> str:
    api_sa = f"sme-api-run@{project}.iam.gserviceaccount.com"
    names = [KEY_ENTRY, *([HOOK_ENTRY] if with_webhook_secret else [])]
    grants = "\n".join(f"  gcloud secrets add-iam-policy-binding {s} --project {project} --member serviceAccount:{api_sa} --role roles/secretmanager.secretAccessor" for s in names)
    return f"""
Next (nothing below was run):
1. Let the API read the secret(s) (an IAM change: it runs only after the owner's OK for these exact commands):
{grants}
2. The staging declared settings now say BILLING_PROVIDER=cashfree and CASHFREE_APP_ID, and name the secret(s) in api.secrets: commit them and deploy the staging API (after calllog.sh 15 is clear, ALLOW_FLAG_CHANGE=BILLING_PROVIDER,CASHFREE_APP_ID,CASHFREE_SECRET_KEY).
3. In Cashfree's TEST dashboard do the six steps at the top of docs/contracts/billing-cashfree.md, then make a Rs 100 top-up in the staging app.
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--i-know-this-writes-staging-secrets", action="store_true")
    ap.add_argument("--project", required=True)
    args = ap.parse_args(argv)
    try:
        if not args.i_know_this_writes_staging_secrets:
            raise RegisterError("Refusing to run: pass --i-know-this-writes-staging-secrets. This writes secrets into the STAGING Google Cloud project.")
        if args.project != STAGING_PROJECT:
            raise RegisterError("Refusing to run: --project is not the staging project.")
        app_id = ask("Paste the Cashfree TEST App ID (shown): ", APP_ID, hidden=False)
        key = ask("Paste the Cashfree TEST Secret Key, cfsk_ma_test_... (hidden): ", SECRET_KEY, hidden=True, twice=True)
        hook = ask("Paste the webhook secret ONLY if Cashfree gave you a separate one (hidden; Enter to skip): ", WEBHOOK_SECRET, hidden=True, optional=True)
        write_secret(args.project, KEY_ENTRY, key)
        if hook:
            write_secret(args.project, HOOK_ENTRY, hook)
        declare(app_id, bool(hook))
        print(f"Stored {KEY_ENTRY}" + (f" and {HOOK_ENTRY}" if hook else "") + " in Secret Manager (staging) and declared the staging settings. No value was printed.")
        print(next_steps(args.project, bool(hook)))
    except RegisterError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing further was written.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())

# ruff: noqa: E501
"""Put the Cashfree LIVE keys into Secret Manager for the PRODUCTION project. It changes NO setting: the API keeps BILLING_PROVIDER unset and CASHFREE_LIVE_OK=false until the go-live sheet says so (owner, 14 Dec 2026).

Run it yourself, in your own terminal (in Claude Code: `! python3 -I scripts/production_cashfree_secrets.py --i-know-this-writes-production-secrets --project stack19-production`). Needs `gcloud auth login` as the owner.
The App ID, the Secret Key and (only if Cashfree gave you a separate one) the webhook secret are typed at HIDDEN prompts: they never appear in the output, a file, the shell history or a log; each goes to
`gcloud secrets ... --data-file=-` on standard input only.

Before: in Cashfree's LIVE dashboard (not Test): Developers > API Keys > Production: the App ID and the Secret Key (`cfsk_ma_prod_...`).

What it does (stops at the first problem, prints no value):
  1. refuses unless the flag is given and the project is stack19-production;
  2. asks for the App ID, the Secret Key (must start with `cfsk_ma_prod_`: a test key is refused, typed twice) and, optionally, a separate webhook secret;
  3. writes `sme-cashfree-app-id`, `sme-cashfree-secret-key` (and `sme-cashfree-webhook-secret`): creates each secret (replicated in asia-south1) or adds a new version when it exists;
  4. changes NO declared setting and makes NO API change;
  5. checks, read-only and WITHOUT reading any value, that each secret has an enabled version, and prints the secret NAMES, the version numbers and the last 4 characters of the App ID and the Secret Key;
  6. prints the next steps (the read grant for the API's service account is an IAM change: printed, not run).
Rotating: run it again (a new version; disable the old one in the console after a deploy took the new one)."""

from __future__ import annotations

import argparse
import getpass
import re
import subprocess
import sys

PRODUCTION_PROJECT = "stack19-production"
REGION = "asia-south1"
APP_ID_ENTRY = "sme-cashfree-app-id"   # the NAME of a Secret Manager entry (a label, not a value)
KEY_ENTRY = "sme-cashfree-secret-key"
HOOK_ENTRY = "sme-cashfree-webhook-secret"
APP_ID = re.compile(r"^[A-Za-z0-9]{6,60}$")
SECRET_KEY = re.compile(r"^cfsk_ma_prod_[A-Za-z0-9_-]{8,400}$")   # a live key may carry "_" or "-" after the prefix and be long (the first version took letters and digits only)
TEST_KEY = re.compile(r"^cfsk_ma_test_")
WEBHOOK_SECRET = re.compile(r"^\S{8,200}$")


class RegisterError(Exception):
    """A readable failure. Messages never contain a secret or gcloud's output."""


def gcloud(args: list[str], *, stdin: str | None = None) -> tuple[int, str]:
    done = subprocess.run(["gcloud", *args], input=stdin, capture_output=True, text=True, check=False)  # noqa: S603, S607
    return done.returncode, done.stdout.strip()


def has_entry(project: str, name: str) -> bool:
    return gcloud(["secrets", "describe", name, "--project", project, "--format=value(name)"])[0] == 0


def write_secret(project: str, name: str, value: str) -> None:
    """Create the entry with this first version, or add a version to the existing one. The value travels on stdin only."""
    if has_entry(project, name):
        if gcloud(["secrets", "versions", "add", name, "--project", project, "--data-file=-"], stdin=value)[0] != 0:
            raise RegisterError(f"Could not add a version to {name}.")
        return
    code, _ = gcloud(["secrets", "create", name, "--project", project, "--replication-policy=user-managed", f"--locations={REGION}", "--labels=app=stack19,kind=cashfree-billing", "--data-file=-"], stdin=value)
    if code != 0:
        raise RegisterError(f"Could not create {name} (is the Secret Manager API on, and are you signed in to gcloud as the owner?).")


def version_exists(project: str, name: str) -> str | None:
    """Read-only: the newest ENABLED version number of a secret, or None. The value is never read (only the list of versions)."""
    code, out = gcloud(["secrets", "versions", "list", name, "--project", project, "--filter=state=ENABLED", "--sort-by=~name", "--limit=1", "--format=value(name)"])
    return out.splitlines()[0].rsplit("/", 1)[-1] if code == 0 and out else None


def clean(typed: str) -> str:
    """What was typed or pasted without any space, tab or line break (a paste often brings a newline or a space at the end)."""
    return re.sub(r"\s+", "", typed)


def shape_facts(typed: str, other: str = "") -> str:
    """Only NON-secret facts about a typed value, so a refusal can be understood: never a character of it."""
    c = clean(typed)
    odd = sum(1 for ch in c if not (ch.isascii() and (ch.isalnum() or ch in "_-")))
    return (f"length {len(c)}, starts with cfsk_ma_prod_: {'yes' if c.startswith('cfsk_ma_prod_') else 'no'}, starts with cfsk_ma_test_: {'yes' if c.startswith('cfsk_ma_test_') else 'no'}, "
            f"underscores {c.count('_')}, hyphens {c.count('-')}, other characters {odd}, had spaces or line breaks: {'yes' if clean(typed) != typed.strip() or typed != typed.strip() else 'no'}, "
            f"same as the App ID: {'yes' if other and c == clean(other) else 'no'}")


def ask(prompt: str, pattern: re.Pattern[str], *, twice: bool = False, optional: bool = False, refuse_test: bool = False, other: str = "") -> str:
    for _ in range(3):
        raw = getpass.getpass(prompt)
        first = clean(raw)
        if optional and not first:
            return ""
        if refuse_test and TEST_KEY.match(first):
            print("That is a TEST key. This script takes only the LIVE key (cfsk_ma_prod_...). Nothing was saved.")
            continue
        if not pattern.fullmatch(first):
            print("That does not look right. Try again (nothing was saved). What the script can tell about it (no characters of it): " + shape_facts(raw, other))
            continue
        if twice and clean(getpass.getpass("Type it once more (hidden): ")) != first:
            print("The two did not match. Try again.")
            continue
        return first
    raise RegisterError("Three tries; stopping. Nothing was written.")


def last4(value: str) -> str:
    return "..." + value[-4:]


def next_steps(project: str, with_webhook_secret: bool) -> str:
    api_sa = f"sme-api-run@{project}.iam.gserviceaccount.com"
    names = [APP_ID_ENTRY, KEY_ENTRY, *([HOOK_ENTRY] if with_webhook_secret else [])]
    grants = "\n".join(f"  gcloud secrets add-iam-policy-binding {s} --project {project} --member serviceAccount:{api_sa} --role roles/secretmanager.secretAccessor" for s in names)
    return f"""
Next (nothing below was run, and nothing is switched on):
1. In the release (not now), the API may read the secrets (an IAM change: only after the owner's OK for these exact commands):
{grants}
2. The settings stay as they are: BILLING_PROVIDER unset, CASHFREE_LIVE_OK=false. The go-live sheet gives the switch lines.
3. In Cashfree's LIVE dashboard set the webhook (the sheet has the five clicks).
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--i-know-this-writes-production-secrets", action="store_true")
    ap.add_argument("--project", required=True)
    args = ap.parse_args(argv)
    try:
        if not args.i_know_this_writes_production_secrets:
            raise RegisterError("Refusing to run: pass --i-know-this-writes-production-secrets. This writes secrets into the PRODUCTION Google Cloud project.")
        if args.project != PRODUCTION_PROJECT:
            raise RegisterError("Refusing to run: --project is not the production project.")
        app_id = ask("Paste the Cashfree LIVE App ID (hidden): ", APP_ID)
        key = ask("Paste the Cashfree LIVE Secret Key, cfsk_ma_prod_... (hidden): ", SECRET_KEY, twice=True, refuse_test=True, other=app_id)
        hook = ask("Paste the webhook secret ONLY if Cashfree gave you a separate one (hidden; Enter to skip): ", WEBHOOK_SECRET, optional=True)
        write_secret(args.project, APP_ID_ENTRY, app_id)
        write_secret(args.project, KEY_ENTRY, key)
        if hook:
            write_secret(args.project, HOOK_ENTRY, hook)
        print("Stored in Secret Manager (production). No value was printed and no setting was changed.")
        shown = {APP_ID_ENTRY: last4(app_id), KEY_ENTRY: last4(key), **({HOOK_ENTRY: "(not shown)"} if hook else {})}
        for name, tail in shown.items():
            version = version_exists(args.project, name)
            if version is None:
                raise RegisterError(f"Check failed: {name} has no enabled version. Look in the Secret Manager page before going on.")
            print(f"  {name}: enabled version {version}, ends {tail}")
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

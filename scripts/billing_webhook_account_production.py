# ruff: noqa: E501
"""Create the billing server account on the PRODUCTION project (15 Dec 2026). Production had none: every order, top-up, number purchase and the Cashfree webhook answered "not available" (503/401)
because the API signs in as this account to record money. docs/runbooks/release-5-money-functions.md step 2 asked for it; this does that step, and only that step.

  cd <a checkout linked to PRODUCTION, e.g. /Volumes/Stack19/stack19/c1-tmp/prod9n-read>
  python3 -I <repo>/scripts/billing_webhook_account_production.py create --dry-run --project-ref ijmsusgyilwskpjxfauu
  python3 -I <repo>/scripts/billing_webhook_account_production.py create --i-know-this-changes-production --project-ref ijmsusgyilwskpjxfauu

It does, in this order, and each step is safe to run again:
  1. makes the secret `sme-billing-webhook-password` in the production Google project with a random password (it is never printed, never in a file, never in an environment variable, and never in an
     argument list: it goes in through stdin);
  2. makes the Auth account (e-mail confirmed, no workspace) with that password, if it does not exist;
  3. registers it: `select app.operator_register_billing_webhook('<address>')` (the database refuses an account that belongs to a workspace or is another kind of system account).
It does NOT give the API read access to the secret (that is a separate IAM step the owner types), changes no API setting, and has no rotate command.
--dry-run only checks the guards and says what it would do; it writes nothing and reads no secret."""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path
from typing import Any

PRODUCTION_REF = "ijmsusgyilwskpjxfauu"
PRODUCTION_NAME = "stack19-production"
GCP_PROJECT = "stack19-production"
ACCOUNT_EMAIL = "billing-webhook@system.example.test"


def _staging() -> Any:
    spec = importlib.util.spec_from_file_location("billing_webhook_account_staging_helpers", Path(__file__).resolve().parent / "billing_webhook_account.py")
    if spec is None or spec.loader is None:
        raise SystemExit("Stopped: the staging helper script is missing.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


h = _staging()
h.GCP_PROJECT = GCP_PROJECT   # the helpers read the project name at call time


def guard(args: argparse.Namespace, linked_ref: str | None) -> None:
    if args.project_ref != PRODUCTION_REF:
        raise h.AccountError("Refusing to run: --project-ref is not the stack19-production project.")
    if linked_ref != PRODUCTION_REF:
        raise h.AccountError("Refusing to run: this folder is not linked to the production project (supabase/.temp/project-ref); run it from a production-linked checkout.")
    if not args.dry_run and not args.i_know_this_changes_production:
        raise h.AccountError("Refusing to run: pass --i-know-this-changes-production (or --dry-run). This creates a secret, an Auth account and a database row on the PRODUCTION project.")


def linked_ref_here() -> str | None:
    path = Path.cwd() / "supabase" / ".temp" / "project-ref"
    return path.read_text().strip() if path.is_file() else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("create",))
    ap.add_argument("--i-know-this-changes-production", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--project-ref", required=True)
    args = ap.parse_args(argv)
    try:
        guard(args, linked_ref_here())
        listed = h.json_from(h.run(["supabase", "projects", "list", "--agent", "no", "-o", "json"]))
        match = [p for p in listed if p.get("id") == PRODUCTION_REF or p.get("ref") == PRODUCTION_REF]
        if len(match) != 1 or match[0].get("name") != PRODUCTION_NAME:
            raise h.AccountError(f"Refusing to run: the project under that ref is not named {PRODUCTION_NAME}.")
        h.register_sql(ACCOUNT_EMAIL)   # the address is checked here, before anything is written
        if args.dry_run:
            exists = h.secret_exists()
            print(f"Dry run: guards passed. The secret {h.VAULT_ENTRY} " + ("already exists (it would be kept)." if exists else "does not exist (it would be created with a random password)."))
            print(f"Dry run: it would then make the Auth account {ACCOUNT_EMAIL} if missing and register it. Nothing was written.")
            return 0
        sb = f"https://{PRODUCTION_REF}.supabase.co"
        keys = h.json_from(h.run(["supabase", "projects", "api-keys", "--project-ref", PRODUCTION_REF, "--agent", "no", "-o", "json"]))
        service = str(next(k["api_key"] for k in keys if k.get("id") == "service_role"))   # in memory only, used for the Auth admin API
        admin = {"apikey": service, "Authorization": f"Bearer {service}"}
        if h.secret_exists():
            password = h.run(["gcloud", "secrets", "versions", "access", "latest", f"--secret={h.VAULT_ENTRY}", f"--project={GCP_PROJECT}"])
        else:
            password = h.new_password()
            h.secret_put(password)
        st, _ = h.http("POST", f"{sb}/auth/v1/admin/users", admin, {"email": ACCOUNT_EMAIL, "password": password, "email_confirm": True, "user_metadata": {}})
        if st not in (200, 201, 422):
            raise h.AccountError(f"Could not create the account (HTTP {st}).")
        print("The account " + ("was created." if st in (200, 201) else "already exists (its password is unchanged)."))
        h.run(["supabase", "db", "query", "--linked", "--agent", "no", h.register_sql(ACCOUNT_EMAIL)])
        print(f"Registered {ACCOUNT_EMAIL} as the billing webhook account. Its password is in Secret Manager (never shown); the runbook names the secret.")
        return 0
    except h.AccountError as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

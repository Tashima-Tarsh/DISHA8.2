"""Canonical Agentic ECS startup. No injected HTML or implicit account creation."""
import base64
import hashlib
import os
import re
from urllib.parse import quote


def prepare_environment(env):
    # CI/local runs provide an explicit database URL. ECS provides RDS secrets.
    if not env.get("AGENTIC_DATABASE_URL"):
        host = env["DISHA_RDS_HOST"]
        if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise RuntimeError("Invalid database host")
        password = quote(env.pop("DISHA_DB_PASSWORD"), safe="")
        env["AGENTIC_DATABASE_URL"] = (
            f"postgresql://agenticpay:{password}@{host}:5432/agenticpay"
            "?sslmode=verify-full&sslrootcert=/opt/disha/rds-ca.pem"
        )
    seed = env.pop("DISHA_ACCOUNT_KEY_SEED", None)
    if seed is not None:
        env["AGENTIC_ACCOUNT_KEY"] = base64.urlsafe_b64encode(
            hashlib.sha256(seed.encode()).digest()
        ).decode()


def main():
    prepare_environment(os.environ)
    args = ["uvicorn", "checkout.agentic_app:app", "--host", "0.0.0.0",
            "--port", os.getenv("PORT", "8080"), "--no-access-log"]
    os.execvp(args[0], args)


if __name__ == "__main__":
    main()

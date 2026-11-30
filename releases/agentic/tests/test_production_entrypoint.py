import base64
import hashlib
from checkout.production_entrypoint import prepare_environment


def test_ecs_rds_and_existing_encryption_key_contract():
    env = {"DISHA_RDS_HOST": "db.example.invalid", "DISHA_DB_PASSWORD": "fixture @:/",
           "DISHA_ACCOUNT_KEY_SEED": "fixture", "AGENTIC_TEST_AUTO": "1"}
    prepare_environment(env)
    assert env["AGENTIC_DATABASE_URL"] == (
        "postgresql://agenticpay:fixture%20%40%3A%2F@db.example.invalid:5432/agenticpay"
        "?sslmode=verify-full&sslrootcert=/opt/disha/rds-ca.pem"
    )
    assert env["AGENTIC_ACCOUNT_KEY"] == base64.urlsafe_b64encode(hashlib.sha256(b"fixture").digest()).decode()
    assert "DISHA_DB_PASSWORD" not in env and "DISHA_ACCOUNT_KEY_SEED" not in env
    assert "AGENTIC_LOGIN_PASSWORD" not in env and "AGENTIC_LOGIN_MERCHANT_ID" not in env
    assert env["AGENTIC_TEST_AUTO"] == "1"


def test_ci_url_and_existing_key_unchanged():
    env = {"AGENTIC_DATABASE_URL": "sqlite:///fixture.db", "AGENTIC_ACCOUNT_KEY": "fixture"}
    original = env.copy()
    prepare_environment(env)
    assert env == original


def test_production_n8n_dispatch_is_private_and_exact():
    import pytest
    from checkout.agentic_worker import N8nProvider

    url = "http://workflow.production.disha.internal:5678/webhook/agentic-pay-dispatch"
    token = "x" * 43
    assert N8nProvider(url, token).url == url
    for invalid in (
        url.replace(":5678", ":5679"),
        url.replace("workflow.production.disha.internal", "example.com"),
        url + "?redirect=1",
        url.replace("/agentic-pay-dispatch", "/other"),
    ):
        with pytest.raises(RuntimeError):
            N8nProvider(invalid, token)
    with pytest.raises(RuntimeError):
        N8nProvider(url, "short")

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from checkout.agentic_app import app
from checkout.agentic_api import digest
from checkout.agentic_storage import metadata, merchants

TABS = ("audit", "daace", "overview", "requests", "transactions", "trust", "ledger", "analytics", "incidents", "infrastructure", "integrations", "settings")

def test_owner_dashboard_authorization_and_queries(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "dashboard.db"))
    metadata.create_all(engine)
    token = "a" * 43
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest(token), raising=False)
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id="b"*32, name="Fixture merchant", token_hash=digest("c"*43)))
    client = TestClient(app)
    try:
        for tab in TABS:
            path = "/api/owner/dashboard/" + tab
            assert client.get(path).status_code == 401
            assert client.get(path, headers={"Authorization": "Bearer " + "c"*43}).status_code == 401
            response = client.get(path, headers={"Authorization": "Bearer " + token})
            assert response.status_code == 200, response.text
            assert isinstance(response.json()["rows"], list)
        assert client.get("/api/owner/dashboard/unknown", headers={"Authorization": "Bearer "+token}).status_code == 404
        assert "QUERY_OK" in client.get("/api/owner/dashboard/infrastructure", headers={"Authorization": "Bearer "+token}).text
        redirect = client.get("/owner", follow_redirects=False)
        assert redirect.headers["location"] == "https://disha8-2.thenitishkr.in/superadmin-login"
    finally:
        engine.dispose()


def test_aws_inventory_and_billing_routes_are_not_shadowed():
    for suffix in ("resources", "billing"):
        matches = [route for route in app.routes
                   if getattr(route, "path", None) == "/api/superadmin/aws/" + suffix
                   and "GET" in (getattr(route, "methods", None) or set())]
        assert len(matches) == 1
        assert matches[0].endpoint.__module__ == "checkout.saas_intel_api"
        assert TestClient(app).get("/api/superadmin/aws/" + suffix).status_code == 401


def test_daace_history_separates_certificate_and_callback(tmp_path, monkeypatch):
    from checkout.agentic_storage import accounts, daace_instances, daace_certificates, callback_outbox
    engine = create_engine("sqlite:///" + str(tmp_path / "daace_history.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("a" * 43), raising=False)
    mid, aid = "b" * 32, "c" * 32
    try:
        with engine.begin() as conn:
            conn.execute(merchants.insert().values(id=mid, name="Fixture", token_hash=digest("d" * 43)))
            conn.execute(accounts.insert().values(id=aid, merchant_id=mid, vpa="fixture@example", bank="Fixture", holder="Fixture", account_cipher="enc", mobile_cipher="enc", last4="1234", account_type="MERCHANT"))
            for sid, state in (("e" * 48, "CLOSED"), ("f" * 48, "TIMEOUT")):
                conn.execute(daace_instances.insert().values(id=sid, public_identity="fixture-"+sid, merchant_id=mid, account_id=aid, amount_paise=100, currency="INR", state=state, receiving_vpa="fixture@example", created_at=1, updated_at=2, terminal=True))
            conn.execute(daace_certificates.insert().values(id="g"*48, daace_id="e"*48, certificate_id="fixture-cert", schema_version="1.1", amount_paise=100, currency="INR", rrn="000000000001", bank_credit_timestamp=2, evidence_digest="h"*64, signature="fixture-only", certified_at=2, canonical_payload="fixture-only"))
            conn.execute(callback_outbox.insert().values(id="i"*48, daace_id="e"*48, merchant_id=mid, callback_url="https://example.invalid", event_type="FIXTURE", payload_hash="j"*64, next_retry_at=2, created_at=2, dead_lettered_at=3))
        response = TestClient(app).get("/api/owner/dashboard/daace", headers={"Authorization": "Bearer " + "a"*43})
        assert response.status_code == 200, response.text
        by_id = {row["session_id"]: row for row in response.json()["rows"]}
        assert by_id["e"*48]["evidence_status"] == "BANK_CREDIT_CERTIFIED"
        assert by_id["e"*48]["callback_status"] == "FAILED"
        assert by_id["f"*48]["evidence_status"] == "TIMEOUT"
        assert by_id["f"*48]["callback_status"] == "NOT_RECORDED"
        own = TestClient(app).get("/api/merchant/daace-history", headers={"Authorization": "Bearer " + "d"*43})
        assert own.status_code == 200, own.text
        assert len(own.json()["rows"]) == 2
        with engine.begin() as conn:
            conn.execute(merchants.insert().values(id="k"*32, name="Other fixture", token_hash=digest("l"*43)))
        other = TestClient(app).get("/api/merchant/daace-history", headers={"Authorization": "Bearer " + "l"*43})
        assert other.status_code == 200, other.text
        assert other.json()["rows"] == []
    finally:
        engine.dispose()

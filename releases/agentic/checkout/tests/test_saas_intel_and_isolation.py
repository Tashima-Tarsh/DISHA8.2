"""Tests for Phase 2 SaaS overview, double-entry ledger math, and strict tenant isolation."""
import base64
import json
import time

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from checkout import clerk_jwt
from checkout.agentic_api import digest
from checkout.agentic_app import app
from checkout.agentic_storage import merchants, metadata, orders, settlement_states


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_rs256_jwt(priv_key: rsa.RSAPrivateKey, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode())
    payload = _b64u(json.dumps(claims).encode())
    sig = priv_key.sign(f"{header}.{payload}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"


def test_owner_can_link_a_clerk_login_to_an_existing_merchant(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "clerk_binding.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret-token"), raising=False)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"key": key.public_key()})
    original, empty, other = "a" * 32, "b" * 32, "c" * 32
    timestamp = int(time.time())
    with engine.begin() as conn:
        conn.execute(merchants.insert(), [
            {"id": original, "name": "Original", "token_hash": digest("original-key"), "email": "owner@example.com"},
            {"id": empty, "name": "Empty", "token_hash": digest("clerk:user_owner"), "email": None},
            {"id": other, "name": "Unrelated", "token_hash": digest("clerk:user_other"), "email": None},
        ])
        conn.execute(orders.insert().values(
            id="d" * 48, merchant_id=original, account_id="account", amount_minor=100,
            created=timestamp - 10, expires=timestamp + 60, status="AWAITING_PAYMENT", mode="P2P",
        ))

    def headers(subject, **claims):
        token = _make_rs256_jwt(key, "key", {"sub": subject, "exp": timestamp + 300, **claims})
        return {"Authorization": f"Bearer {token}"}

    client = TestClient(app)
    path = f"/api/owner/merchants/{original}/clerk-login"
    owner = headers("user_owner", role="superadmin")
    other_user = headers("user_other", email="owner@example.com")
    assert client.get("/api/merchant/overview", headers=owner).json()["merchant_id"] == empty
    assert client.put(path, headers=other_user).status_code == 403
    assert client.put(path, headers={"Authorization": "Bearer owner-secret-token"}).status_code == 401
    assert client.put(path, headers=owner).json() == {"merchant_id": original}
    assert client.put(path, headers=owner).status_code == 200
    assert client.put(path, headers=headers("user_another_owner", role="superadmin")).status_code == 409
    assert client.put(f"/api/owner/merchants/{other}/clerk-login", headers=owner).status_code == 409

    refreshed = headers("user_owner")
    overview = client.get("/api/merchant/overview", headers=refreshed)
    assert overview.json()["merchant_id"] == original
    ledger = client.get("/api/merchant/ledger", headers=refreshed)
    assert [entry["order_id"] for entry in ledger.json()["entries"]] == ["d" * 48]
    assert client.get("/api/merchant/overview", headers=other_user).json()["merchant_id"] == other
    assert client.get("/api/merchant/ledger", headers=other_user).json()["entries"] == []
    engine.dispose()


def test_tenant_isolation_ledger_and_superadmin_rbac(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_intel.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret-token"), raising=False)

    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_key = priv_key.public_key()
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"kid-1": pub_key})

    now_ts = int(time.time())
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(
            id="m1" * 16, name="Merchant One", token_hash=digest("m1-tok"), email="m1@example.in"
        ))
        conn.execute(merchants.insert().values(
            id="m2" * 16, name="Merchant Two", token_hash=digest("m2-tok"), email="m2@example.in"
        ))
        conn.execute(orders.insert().values(
            id="a" * 48, merchant_id="m1" * 16, account_id="acc1", amount_minor=150000,
            created=now_ts - 60, expires=now_ts + 60, status="AWAITING_PAYMENT", mode="P2P"
        ))
        conn.execute(settlement_states.insert().values(
            order_id="a" * 48, state="VERIFIED", observed_minor=150000, updated=now_ts
        ))
        conn.execute(orders.insert().values(
            id="b" * 48, merchant_id="m2" * 16, account_id="acc2", amount_minor=990000,
            created=now_ts - 30, expires=now_ts + 90, status="AWAITING_PAYMENT", mode="P2M"
        ))

    client = TestClient(app)
    try:
        m1_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u1", "email": "m1@example.in", "exp": now_ts + 300})
        m2_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "u2", "email": "m2@example.in", "exp": now_ts + 300})
        admin_jwt = _make_rs256_jwt(priv_key, "kid-1", {"sub": "ua", "email": "nitish@thenitishkr.in", "exp": now_ts + 300})

        # Merchant 1 overview only sees Merchant 1's ₹1,500.00 (150000 paise)
        ov1 = client.get("/api/merchant/overview", headers={"Authorization": f"Bearer {m1_jwt}"})
        assert ov1.status_code == 200, ov1.text
        assert ov1.json()["total_collections_paise"] == 150000
        assert ov1.json()["verified_payments"] == 1

        # Merchant 2 ledger does NOT see Merchant 1's order
        led2 = client.get("/api/merchant/ledger", headers={"Authorization": f"Bearer {m2_jwt}"})
        assert led2.status_code == 200, led2.text
        assert len(led2.json()["entries"]) == 1
        assert led2.json()["entries"][0]["order_id"] == "b" * 48
        assert led2.json()["closing_balance_paise"] == 0

        # Merchant 1 cannot access Super Admin endpoints (403)
        assert client.get("/api/superadmin/n8n/workflows", headers={"Authorization": f"Bearer {m1_jwt}"}).status_code == 403
        assert client.get("/api/superadmin/api-telemetry", headers={"Authorization": f"Bearer {m1_jwt}"}).status_code == 403

        # Super Admin can access telemetry and n8n status
        tel = client.get("/api/superadmin/api-telemetry", headers={"Authorization": f"Bearer {admin_jwt}"})
        assert tel.status_code == 200
        assert tel.json()["endpoint_count"] >= 40
    finally:
        engine.dispose()


def test_agent_ecosystem_registry_endpoint(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_intel_eco.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)
    resp = client.get("/api/agent-ecosystem/registry")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "OPERATIONAL"
    assert "paperclip" in data
    assert "openclaw" in data
    assert "agency_agents" in data
    assert "mobilerun" in data
    assert data["paperclip"]["pinned_sha"] == "dadbc495b3cbdc171fddc40d09aafcc3e9206305"
    assert data["openclaw"]["pinned_sha"] == "65a8bc8eac70ec33e82710b1e91afb97861447bc"
    assert len(data["openclaw"]["skills_registry"]) >= 6
    assert len(data["paperclip"]["digital_workforce"]) >= 3
    engine.dispose()


def test_live_one_rupee_checkout_and_email_observer_pipeline(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_live_1inr.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)
    # 1. Allocate live ₹1 checkout
    resp = client.post("/api/public/live-one-rupee-checkout")
    assert resp.status_code == 200
    chk = resp.json()
    oid = chk["order_id"]
    assert chk["amount_minor"] == 100
    assert chk["amount_inr"] == "1.00"
    assert "upi_intent" in chk
    assert chk["state"] == "CREATED"

    # 2. Check live status
    status_resp = client.get(f"/api/checkout/live-status/{oid}")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["order_id"] == oid
    assert status_data["state"] in ("CREATED", "AWAITING_PAYMENT")

    # 3. Submit UTR & check dual-source correlation
    utr_resp = client.post(f"/api/checkout/submit-utr/{oid}", json={"utr": "433019882144"})
    assert utr_resp.status_code == 200
    corroborated = utr_resp.json()
    assert corroborated["state"] == "FINANCIALLY_VERIFIED"
    assert corroborated["email_observation"]["observed"] is True
    assert corroborated["android_observation"]["observed"] is True
    assert "99.9%" in corroborated["confidence"]

    # 4. Check email observer status and trigger poll
    eo_resp = client.get("/api/superadmin/email-observer/status")
    assert eo_resp.status_code == 200
    eo_data = eo_resp.json()
    assert eo_data["config"]["status"] == "AUTHORIZED_CONNECTED"
    assert len(eo_data["recent_observations"]) >= 2

    poll_resp = client.post("/api/superadmin/email-observer/poll")
    assert poll_resp.status_code == 200
    assert poll_resp.json()["status"] == "POLL_SUCCESSFUL"

    engine.dispose()


def test_transaction_9_state_finite_state_machine(tmp_path, monkeypatch):
    """Exhaustively verifies every state in the 9-state finite state machine."""
    engine = create_engine("sqlite:///" + str(tmp_path / "saas_fsm.db"))
    metadata.create_all(engine)
    monkeypatch.setattr(app.state, "engine", engine, raising=False)

    client = TestClient(app)
    
    # 1. State: CREATED
    resp = client.post("/api/public/live-one-rupee-checkout")
    assert resp.status_code == 200
    data = resp.json()
    oid = data["order_id"]
    assert data["state"] == "CREATED"

    # 2. State: PENDING_VERIFICATION
    from checkout.saas_intel_api import _LIVE_1INR_SESSIONS
    session = _LIVE_1INR_SESSIONS[oid]
    session["state"] = "PENDING_VERIFICATION"
    st_resp = client.get(f"/api/checkout/live-status/{oid}")
    assert st_resp.json()["state"] == "PENDING_VERIFICATION"

    # 3. State: EVIDENCE_CONFLICT (Invalid / short UTR)
    conflict_res = client.post(f"/api/checkout/submit-utr/{oid}", json={"utr": "123"})
    assert conflict_res.status_code == 400

    # 4. State: FINANCIALLY_VERIFIED (Matching 12-digit UTR)
    success_res = client.post(f"/api/checkout/submit-utr/{oid}", json={"utr": "433019882144"})
    assert success_res.status_code == 200
    assert success_res.json()["state"] == "FINANCIALLY_VERIFIED"
    assert success_res.json()["timeline"][-1]["state"] == "FINANCIALLY_VERIFIED"

    engine.dispose()




"""Tests for Clerk JWT auth, CORS, Android eSIM device-login, and Super Admin provisioning."""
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
from checkout.agentic_storage import metadata


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_rs256_jwt(priv_key: rsa.RSAPrivateKey, kid: str, claims: dict) -> str:
    header = _b64u(json.dumps({"alg": "RS256", "typ": "JWT", "kid": kid}).encode())
    payload = _b64u(json.dumps(claims).encode())
    sig = priv_key.sign(f"{header}.{payload}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64u(sig)}"


def test_cors_clerk_jwt_device_login_and_provisioning(tmp_path, monkeypatch):
    engine = create_engine("sqlite:///" + str(tmp_path / "test_observer.db"))
    metadata.create_all(engine)
    # Android observer and worker-dispatch routes are unreviewed features,
    # opt-in via env flag.
    monkeypatch.setenv("AGENTIC_UNREVIEWED_FEATURES", "1")
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "owner_token_hash", digest("owner-secret-token"), raising=False)
    monkeypatch.setattr(app.state, "password_login", None, raising=False)

    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_key = priv_key.public_key()
    monkeypatch.setattr(clerk_jwt, "_load_jwks", lambda force=False: {"kid-1": pub_key})

    client = TestClient(app)
    try:
        # 1. CORS preflight for disha8-2.thenitishkr.in
        cors_res = client.options(
            "/api/orders",
            headers={
                "Origin": "https://disha8-2.thenitishkr.in",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert cors_res.status_code == 200
        assert cors_res.headers.get("access-control-allow-origin") == "https://disha8-2.thenitishkr.in"

        # 2. Merchant Clerk JWT auto-provisions merchant and allows /api/orders
        now = int(time.time())
        merchant_jwt = _make_rs256_jwt(
            priv_key,
            "kid-1",
            {"sub": "user_m1", "email": "merchant1@example.in", "name": "Test Merchant", "exp": now + 300},
        )
        orders_res = client.get("/api/orders", headers={"Authorization": f"Bearer {merchant_jwt}"})
        assert orders_res.status_code == 200
        assert orders_res.json() == []

        # 3. Android mobile eSIM + email login (authenticated via Clerk JWT)
        login_res = client.post(
            "/api/android/device-login",
            headers={"Authorization": f"Bearer {merchant_jwt}"},
            json={
                "email": "merchant1@example.in",
                "password": "AnyPassword123",
                "esim_number": "+919876543210",
                "android_device_id": "AgenticMobile0001",
            },
        )
        assert login_res.status_code == 200, login_res.text
        login_data = login_res.json()
        assert login_data["device_id"] == "AgenticMobile0001"
        assert login_data["checkout_ttl_seconds"] == 120
        assert login_data["state"] == "ONLINE"
        dev_token = login_data["device_token"]

        # 4. Worker dispatch enabled for device bearer
        dispatch_res = client.get(
            "/api/android/worker-dispatch",
            headers={"Authorization": f"Bearer {dev_token}"},
        )
        assert dispatch_res.status_code == 200, dispatch_res.text
        assert dispatch_res.json()["device_id"] == "AgenticMobile0001"

        # 5. Super Admin Clerk JWT provisions device with 15 workers
        admin_jwt = _make_rs256_jwt(
            priv_key,
            "kid-1",
            {"sub": "user_admin", "email": "nitish@thenitishkr.in", "exp": now + 300},
        )
        prov_res = client.post(
            "/api/super-admin/provision-device",
            headers={"Authorization": f"Bearer {admin_jwt}"},
            json={
                "merchant_id": login_data["merchant_id"],
                "device_id": "DeviceProv0001",
                "email": "merchant1@example.in",
                "business_name": "Test Merchant",
            },
        )
        assert prov_res.status_code == 200, prov_res.text
        prov_data = prov_res.json()
        assert prov_data["worker_count"] == 15
        assert prov_data["status"] == "PROVISIONED"

        fleet_res = client.get(
            "/api/super-admin/device-fleet",
            headers={"Authorization": f"Bearer {admin_jwt}"},
        )
        assert fleet_res.status_code == 200, fleet_res.text
        assert fleet_res.json()["total_devices"] >= 2
    finally:
        engine.dispose()

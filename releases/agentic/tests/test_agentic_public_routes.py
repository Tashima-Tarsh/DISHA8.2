from fastapi.testclient import TestClient

from checkout.agentic_app import app


SITE = "https://disha8-2.thenitishkr.in"

def test_public_entry_points_redirect_to_react_only():
    client = TestClient(app, follow_redirects=False)
    for path,target in (("/", "/"),("/admin","/superadmin-login"),("/owner","/superadmin-login"),("/merchant","/merchant-login"),("/agents","/agent-portal"),("/android/workspace","/owner-dashboard")):
        response=client.get(path)
        assert response.status_code==307
        assert response.headers["location"]==SITE+target
        assert response.headers["cache-control"]=="no-store"
    oid="a"*48
    assert client.get("/checkout/invalid").status_code==404
    for path in ("/checkout/"+oid,"/checkout/"+oid+"/diagnostics"):
        assert client.get(path).headers["location"]==SITE+"/checkout/"+oid
    for path in ("/assets/checkout.html","/assets/portal.html","/assets/signup.html","/research/vision-uat","/research/split-screen"):
        assert client.get(path).status_code==404
    assert client.get("/api/android/workspace/status").status_code==401


def test_merchant_signup_redirects_to_the_react_account_form():
    client = TestClient(app, follow_redirects=False)
    response = client.get("https://merchant.disha8-2.thenitishkr.in/sign-up")
    assert response.status_code == 307
    assert response.headers["location"] == SITE + "/merchant-login?signup=1"
    assert client.get("https://superadmin.disha8-2.thenitishkr.in/sign-up").status_code == 404


def test_public_test_checkout_is_opt_in_read_only_and_exact_amount(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, select, func
    from checkout.agentic_api import now
    from checkout.agentic_storage import accounts, amount_reservations, merchants, metadata, orders

    engine = create_engine("sqlite:///" + str(tmp_path / "test-checkout.db"))
    metadata.create_all(engine)
    merchant, account, order_id = "a" * 32, "b" * 32, "c" * 48
    try:
        monkeypatch.setattr(app.state, "engine", engine, raising=False)
        client = TestClient(app, follow_redirects=False)
        monkeypatch.delenv("AGENTIC_TEST_AUTO", raising=False)
        monkeypatch.delenv("AGENTIC_TEST_AMOUNT_MINOR", raising=False)
        monkeypatch.delenv("AGENTIC_TEST_ORDER_ID", raising=False)
        assert client.get("/agenticcheckouttest").status_code == 404
        monkeypatch.setenv("AGENTIC_TEST_ORDER_ID", "https://example.invalid/")
        assert client.get("/agenticcheckouttest").status_code == 404
        monkeypatch.setenv("AGENTIC_TEST_ORDER_ID", order_id)
        assert client.get("/agenticcheckouttest").status_code == 404
        with engine.begin() as conn:
            conn.execute(merchants.insert().values(id=merchant, name="fixture", token_hash="d" * 64))
            conn.execute(accounts.insert().values(id=account, merchant_id=merchant, vpa="fixture@example",
                bank="fixture", holder="fixture", account_cipher="fixture", mobile_cipher="fixture",
                last4="0000", account_type="PERSONAL"))
            conn.execute(orders.insert().values(id=order_id, merchant_id=merchant, account_id=account,
                amount_minor=100, created=now(), expires=now()+1800, status="AWAITING_PAYMENT"))
        assert client.get("/agenticcheckouttest").status_code == 404
        with engine.begin() as conn:
            conn.execute(amount_reservations.insert().values(order_id=order_id, account_id=account, payable_minor=101))
        assert client.get("/agenticcheckouttest").status_code == 404
        monkeypatch.setenv("AGENTIC_TEST_AMOUNT_MINOR", "101")
        assert client.get("/agenticcheckouttest").status_code == 303
        for invalid in ("0", "1.01", "200", "-101", "abc"):
            # 200 is syntactically valid but must not match the reserved 101.
            monkeypatch.setenv("AGENTIC_TEST_AMOUNT_MINOR", invalid)
            assert client.get("/agenticcheckouttest").status_code == 404
        monkeypatch.setenv("AGENTIC_TEST_AMOUNT_MINOR", "101")
        for _ in range(3):
            response = client.get("/agenticcheckouttest")
            assert response.status_code == 303
            assert response.headers["location"] == SITE + "/checkout/" + order_id
            assert response.headers["cache-control"] == "no-store"
        with engine.begin() as conn:
            assert conn.scalar(select(func.count()).select_from(orders)) == 1
            assert conn.scalar(select(func.count()).select_from(amount_reservations)) == 1
            assert conn.scalar(select(orders.c.status)) == "AWAITING_PAYMENT"
            conn.execute(orders.update().values(expires=now()-1))
        assert client.get("/agenticcheckouttest").status_code == 410
        with engine.begin() as conn:
            conn.execute(orders.update().values(expires=now()+1800, status="PENDING"))
        assert client.get("/agenticcheckouttest").status_code == 410
    finally:
        engine.dispose()


def test_daace_checkout_is_read_only_on_get_idempotent_and_exclusive(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, select, func
    from checkout import agentic_daace
    from checkout.agentic_storage import accounts, merchants, metadata, orders, daace_instances, email_test_config
    engine = create_engine("sqlite:///" + str(tmp_path / "auto-daace.db"))
    metadata.create_all(engine)
    merchant, account = "a"*32, "b"*32
    origin = SITE
    monkeypatch.setattr(app.state,"engine",engine,raising=False)
    monkeypatch.setattr(app.state,"owner_token_hash","f"*64,raising=False)
    monkeypatch.setenv("AGENTIC_TEST_AUTO","1")
    with engine.begin() as conn:
        conn.execute(merchants.insert().values(id=merchant,name="fixture",token_hash="d"*64))
        conn.execute(accounts.insert().values(id=account,merchant_id=merchant,vpa="fixture@example",
            bank="fixture",holder="fixture",account_cipher="fixture",mobile_cipher="fixture",last4="0000",account_type="PERSONAL"))
        conn.execute(email_test_config.insert().values(id=1,account_id=account,mailbox="owner@gmail.com",
            sender="alert@bank.example",credential_cipher="fixture",version="v",status="CONNECTED_MONITORING"))
    try:
        a,b = [TestClient(app,base_url=origin,follow_redirects=False) for _ in range(2)]
        endpoint="/api/agenticcheckouttest"
        url=endpoint+"?amount_minor=100"
        assert a.post(url,headers={"origin":origin}).status_code==403
        assert a.get(endpoint).json()=={"ready":True}
        assert a.post(endpoint,headers={"origin":origin}).status_code==422
        assert a.post(url,headers={"origin":"https://example.invalid"}).status_code==403
        with engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(daace_instances))==0
        response=a.post(url,headers={"origin":origin})
        assert response.status_code==200,response.text
        path=response.json()["checkout_path"]
        oid=path.rsplit("/",1)[-1]
        assert a.post(url,headers={"origin":origin}).json()["checkout_path"]==path
        assert a.get(url).json()["checkout_path"]==path
        assert a.get(path).headers["location"]==SITE+path
        assert b.get(url).json()=={"ready":True}
        assert b.post(url,headers={"origin":origin}).status_code==409
        assert a.post(endpoint+"?amount_minor=10000",headers={"origin":origin}).status_code==409
        info=a.get("/api/daace/"+oid).json()
        assert info["amount_paise"]==100 and info["state"]=="RESERVED"
        assert "test_session_digest" not in info
        with engine.begin() as conn:
            assert conn.scalar(select(func.count()).select_from(orders))==0
            agentic_daace.close_daace(conn,daace_id=oid)
        fresh=b.post(url,headers={"origin":origin})
        assert fresh.status_code==200 and fresh.json()["checkout_path"]!=path
        monkeypatch.setenv("AGENTIC_TEST_AUTO","0")
        assert a.post(url,headers={"origin":origin}).status_code==404
    finally:
        engine.dispose()

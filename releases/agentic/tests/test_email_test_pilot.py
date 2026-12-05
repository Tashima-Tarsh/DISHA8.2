import hashlib
import time
from email.message import EmailMessage
from email.utils import formatdate
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from checkout.agentic_app import app
from checkout.agentic_storage import metadata, accounts, merchants, orders, amount_reservations, email_test_config, email_test_orders, email_test_observations, evidence_consumption, callback_outbox
from checkout.email_test_pilot import parse_verified_message, match_observation, payment_reference

def test_signed_credit_parser(monkeypatch):
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify",lambda *a,**k: True)
    msg=EmailMessage()
    msg["From"]="alert@bank.example"
    msg["To"]="owner@gmail.com"
    msg["Date"]=formatdate(usegmt=True)
    msg["Subject"]="UPI credit"
    msg["DKIM-Signature"]="d=bank.example; h=from:to:date:subject; b=fixture"
    msg.set_content("UPI account XXXX1234 credited with INR 1.00. RRN: 123456789012.\nRemarks: "+payment_reference("c"*48))
    p=parse_verified_message(msg.as_bytes(),"owner@gmail.com","alert@bank.example","test@bank","1234")
    assert p["reference"]=="123456789012" and p["amount_minor"]==100
    assert p["order_reference"]==payment_reference("c"*48)
    msg.set_content("UPI account XXXX1234 credited with INR 1.00. RRN: 123456789012.")
    assert parse_verified_message(msg.as_bytes(),"owner@gmail.com","alert@bank.example","test@bank","1234")["order_reference"] is None
    msg.set_content("UPI account XXXX1234 credited with INR 1.00. RRN: 123456789012.\nRemarks: "+payment_reference("c"*48))
    assert parse_verified_message(msg.as_bytes(),"owner@gmail.com","alert@bank.example","test@bank","9999") is None
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify",lambda *a,**k: False)
    assert parse_verified_message(msg.as_bytes(),"owner@gmail.com","alert@bank.example","test@bank","1234") is None

def test_durable_rrn_and_no_financial_settlement(tmp_path,monkeypatch):
    e=create_engine("sqlite:///"+str(tmp_path/"pilot.db"))
    metadata.create_all(e)
    monkeypatch.setattr(app.state,"engine",e,raising=False)
    t=int(time.time())
    mid,aid,oid="a"*32,"b"*32,"c"*48
    url="https://checkout.disha8-2.thenitishkr.in/api/callbacks/credit"
    monkeypatch.setenv("AGENTIC_TEST_CALLBACK_URL",url)
    monkeypatch.setenv("AGENTIC_CALLBACK_ALLOWED_URLS",url)
    cfg=dict(id=1,account_id=aid,mailbox="owner@gmail.com",sender="alert@bank.example",credential_cipher="fixture",version="v",status="CONNECTED_MONITORING")
    with e.begin() as c:
        c.execute(merchants.insert().values(id=mid,name="test",token_hash="d"*64))
        c.execute(accounts.insert().values(id=aid,merchant_id=mid,vpa="test@bank",bank="bank",holder="test",account_cipher="fixture",mobile_cipher="fixture",last4="1234",account_type="PERSONAL"))
        c.execute(email_test_config.insert().values(**cfg))
        c.execute(orders.insert().values(id=oid,merchant_id=mid,account_id=aid,amount_minor=100,created=t-5,expires=t+115,status="PENDING"))
        c.execute(email_test_orders.insert().values(order_id=oid,account_id=aid,config_version="v"))
        other="f"*48
        c.execute(orders.insert().values(id=other,merchant_id=mid,account_id=aid,amount_minor=100,created=t-5,expires=t+115,status="PENDING"))
        c.execute(email_test_orders.insert().values(order_id=other,account_id=aid,config_version="v"))
        p=dict(reference="123456789012",order_reference=payment_reference(oid),amount_minor=100,sent_at=t,message_digest="e"*64)
        assert not match_observation(c,cfg,{**p,"order_reference":payment_reference("0"*48)},t)
        assert not match_observation(c,cfg,{k:v for k,v in p.items() if k!="order_reference"},t)
        assert not match_observation(c,cfg,{**p,"sent_at":t-6},t)
        assert not match_observation(c,cfg,{**p,"amount_minor":101},t)
        assert match_observation(c,cfg,p,t)
        assert not match_observation(c,cfg,p,t)
        assert set(c.scalars(select(orders.c.status)))=={"PENDING"}
        assert c.scalar(select(email_test_observations.c.order_id))==oid
        assert not match_observation(c,cfg,{**p,"order_reference":payment_reference(other)},t)
        assert c.scalar(select(evidence_consumption.c.order_id)) is None
        assert '"rrn": "123456789012"' in c.scalar(select(callback_outbox.c.payload_json))
    client=TestClient(app)
    with e.begin() as c:
        row=c.execute(select(callback_outbox)).mappings().one()
        assert row["callback_url"] == url
    headers={"Idempotency-Key":row["id"],"X-Disha-Event":"EMAIL_CREDIT_OBSERVED","X-Disha-Order":oid,"Content-Type":"application/json"}
    endpoint="/api/callbacks/credit"
    assert client.post(endpoint,content=row["payload_json"],headers=headers).status_code==204
    assert client.post(endpoint,content=row["payload_json"],headers=headers).status_code==204
    assert client.post(endpoint,content="{}",headers=headers).status_code==404
    assert client.post(endpoint,content=row["payload_json"],headers={**headers,"Idempotency-Key":"cb_"+"0"*44}).status_code==404
    assert client.post(endpoint,content=row["payload_json"],headers={**headers,"X-Disha-Order":other}).status_code==404
    with e.begin() as c:
        assert set(c.scalars(select(orders.c.status)))=={"PENDING"}
        assert c.scalar(select(evidence_consumption.c.order_id)) is None
    data=client.get("/api/checkout/"+oid+"/email-observation").json()
    assert data["rrn"]=="123456789012" and data["financially_verified"] is False
    assert data["payment_reference"]==payment_reference(oid)
    assert client.get("/api/checkout/"+other+"/email-observation").json()["observed"] is False
    assert data["observed_at"] == t
    # Pre-migration observations have no independently correlated order reference.
    with e.begin() as c:
        c.execute(email_test_observations.insert().values(
            order_id=other, account_id=aid, reference="987654321098",
            amount_minor=100, message_digest="1"*64, sent_at=t, observed_at=t))
    historical=client.get("/api/checkout/"+other+"/email-observation").json()
    assert historical["observed"] is False and historical["rrn"] is None
    assert historical["financially_verified"] is False
    from checkout.agentic_api import dispatch_callback
    sent=[]
    monkeypatch.setattr("checkout.agentic_api.send_callback",lambda *args: sent.append(args))
    with e.begin() as c:
        row=c.execute(select(callback_outbox)).mappings().one()
        assert dispatch_callback(c,row,t) is True
        assert len(sent)==1
        # Simulate a legacy callback whose observation was never exact-matched.
        c.execute(email_test_observations.update().where(
            email_test_observations.c.order_id==oid).values(order_reference=None))
        assert dispatch_callback(c,row,t) is None
        assert len(sent)==1

    assert client.get("/api/superadmin/email-observer/status").status_code==401
    assert client.post("/api/superadmin/email-observer/poll").status_code==401
    assert client.post("/api/checkout/submit-utr/"+oid,json={"utr":"123456789012"}).status_code==410
    e.dispose()


def test_external_callback_configuration_is_optional(tmp_path, monkeypatch):
    from checkout.agentic_owner_dashboard import external_callback_status
    e = create_engine("sqlite:///" + str(tmp_path / "callbacks.db"))
    metadata.create_all(e)
    monkeypatch.delenv("AGENTIC_CALLBACK_ALLOWED_URLS", raising=False)
    url = "https://merchant.example/callback"
    mid = "a" * 32
    with e.begin() as c:
        assert external_callback_status(c) == "NOT_REQUIRED"
        c.execute(merchants.insert().values(id=mid, name="test", token_hash="d"*64, callback_url=url))
        assert external_callback_status(c) == "CONFIGURATION_REQUIRED"
        monkeypatch.setenv("AGENTIC_CALLBACK_ALLOWED_URLS", url)
        assert external_callback_status(c) == "CONFIGURED"
        monkeypatch.setenv("AGENTIC_CALLBACK_ALLOWED_URLS", "https://merchant.example/other")
        assert external_callback_status(c) == "CONFIGURATION_REQUIRED"
    e.dispose()


def test_bank_html_credit_and_missing_reference(monkeypatch):
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify", lambda *a, **k: True)
    msg = EmailMessage()
    msg["From"] = "noreply@slice.bank.in"
    msg["To"] = "owner@gmail.com"
    msg["Date"] = formatdate(usegmt=True)
    msg["Subject"] = "UPI credit"
    msg["DKIM-Signature"] = "d=slice.bank.in; h=from:to:date:subject; b=fixture"
    reference = payment_reference("c" * 48)
    alert = "<p>UPI account XXXX4784 credited with &#8377;1.00</p><table><tr><td>RRN:</td><td>123456789012</td></tr></table>"
    def parse(html):
        msg.set_content(html, subtype="html")
        return parse_verified_message(msg.as_bytes(), "owner@gmail.com", "noreply@slice.bank.in", "test@bank", "4784")
    assert parse(alert)["order_reference"] is None
    assert parse(alert + "<script>Remarks: " + reference + "</script>")["order_reference"] is None
    assert parse(alert + "<span hidden>Remarks: " + reference + "</span>")["order_reference"] is None
    parsed = parse(alert + "<p>Remarks: <b>" + reference + "</b></p>")
    assert parsed["reference"] == "123456789012"
    assert parsed["order_reference"] == reference
    assert parsed["amount_minor"] == 100


def test_manual_mailbox_probe_without_order(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from checkout.email_test_pilot import poll_once
    e = create_engine("sqlite:///" + str(tmp_path / "probe.db"))
    metadata.create_all(e)
    mid, aid = "a" * 32, "b" * 32
    with e.begin() as c:
        c.execute(merchants.insert().values(id=mid, name="test", token_hash="d"*64))
        c.execute(accounts.insert().values(id=aid, merchant_id=mid, vpa="test@bank", bank="bank", holder="test", account_cipher="fixture", mobile_cipher="fixture", last4="4784", account_type="PERSONAL"))
        c.execute(email_test_config.insert().values(id=1, account_id=aid, mailbox="owner@gmail.com", sender="noreply@slice.bank.in", credential_cipher="fixture", version="v", status="CONNECTED_MONITORING", last_poll=int(time.time())))
    service = SimpleNamespace(state=SimpleNamespace(engine=e, account_cipher=SimpleNamespace(decrypt=lambda value: b"fixture")))
    seen = []
    def connected(mailbox, password, sender):
        assert sender == "noreply@slice.bank.in"
        seen.append(mailbox)
        return iter(())
    monkeypatch.setattr("checkout.email_test_pilot.messages", connected)
    monkeypatch.setattr("checkout.email_test_pilot.idle_wait", lambda *args, **kwargs: False)
    assert poll_once(service) == 0 and not seen
    report={}
    assert poll_once(service, check_mailbox=True, report=report) == 0 and seen == ["owner@gmail.com"]
    assert report["status"] == "CONNECTED_MONITORING"
    assert report["counts"] == {}
    assert isinstance(report["idle_latency_ms"], int)
    from checkout.email_test_pilot import POLL_LOCK
    with POLL_LOCK:
        busy={}
        assert poll_once(service,check_mailbox=True,report=busy)==0
        assert busy=={"status":"POLL_BUSY","counts":{}}
    assert seen==["owner@gmail.com"]
    with e.connect() as c:
        assert c.scalar(select(email_test_config.c.last_poll)) is not None
    def failed(*args):
        raise OSError("fixture")
    monkeypatch.setattr("checkout.email_test_pilot.messages", failed)
    assert poll_once(service, check_mailbox=True) == 0
    with e.connect() as c:
        assert c.scalar(select(email_test_config.c.status)) == "POLL_FAILED"
    e.dispose()


def test_multiple_signatures_require_verified_bank_signature(monkeypatch):
    msg = EmailMessage()
    msg["From"] = "noreply@slice.bank.in"
    msg["To"] = "owner@gmail.com"
    msg["Date"] = formatdate(usegmt=True)
    msg["Subject"] = "UPI credit"
    msg["DKIM-Signature"] = "d=mail-provider.example; h=from:to:date:subject; b=fixture"
    msg["DKIM-Signature"] = "d=slice.bank.in; h=from:to:date:subject; b=fixture"
    msg.set_content("<p>UPI account XXXX4784 credited with INR 1.00.</p><p>RRN: 123456789012</p><p>Remarks: "+payment_reference("c"*48)+"</p>", subtype="html")
    attempted = []
    def verify(self, idx=0):
        attempted.append(idx)
        return idx == 1
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify", verify)
    assert parse_verified_message(msg.as_bytes(), "owner@gmail.com", "noreply@slice.bank.in", "test@bank", "4784")
    assert attempted == [1]
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify", lambda self, idx=0: idx == 0)
    assert parse_verified_message(msg.as_bytes(), "owner@gmail.com", "noreply@slice.bank.in", "test@bank", "4784") is None
    msg.replace_header("DKIM-Signature", "d=slice.bank.in; h=from:to:date:subject; l=1; b=fixture")
    assert parse_verified_message(msg.as_bytes(), "owner@gmail.com", "noreply@slice.bank.in", "test@bank", "4784") is None


def test_rrn_only_is_durable_but_never_order_evidence(tmp_path):
    from checkout.agentic_storage import email_unassigned_credits
    from checkout.email_test_pilot import record_unassigned_credit
    e = create_engine("sqlite:///" + str(tmp_path / "unassigned.db"))
    metadata.create_all(e)
    mid, aid, oid = "a"*32, "b"*32, "c"*48
    t = int(time.time())
    cfg = dict(id=1, account_id=aid, mailbox="owner@gmail.com", sender="noreply@slice.bank.in", credential_cipher="fixture", version="v", status="CONNECTED_MONITORING")
    parsed = dict(reference="123456789012", order_reference=None, amount_minor=100, sent_at=t, message_digest="e"*64)
    with e.begin() as c:
        c.execute(merchants.insert().values(id=mid,name="test",token_hash="d"*64))
        c.execute(accounts.insert().values(id=aid,merchant_id=mid,vpa="test@bank",bank="bank",holder="test",account_cipher="fixture",mobile_cipher="fixture",last4="4784",account_type="PERSONAL"))
        c.execute(email_test_config.insert().values(**cfg))
        c.execute(orders.insert().values(id=oid,merchant_id=mid,account_id=aid,amount_minor=100,created=t-5,expires=t+115,status="PENDING"))
        c.execute(email_test_orders.insert().values(order_id=oid,account_id=aid,config_version="v"))
        assert record_unassigned_credit(c,cfg,parsed,t)
        assert not record_unassigned_credit(c,cfg,parsed,t)
        assert not record_unassigned_credit(c,{**cfg,"version":"stale"},parsed,t)
        assert not match_observation(c,cfg,parsed,t)
        assert c.scalar(select(email_unassigned_credits.c.reference)) == parsed["reference"]
        assert c.scalar(select(email_test_observations.c.order_id)) is None
        assert c.scalar(select(callback_outbox.c.id)) is None
        assert c.scalar(select(orders.c.status)) == "PENDING"
    e.dispose()


def test_slice_credit_with_balance_and_rejection_diagnostics(monkeypatch):
    from collections import Counter
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify",lambda *a,**k: True)
    msg=EmailMessage()
    msg["From"]="noreply@slice.bank.in"
    msg["To"]="owner@gmail.com"
    msg["Date"]=formatdate(usegmt=True)
    msg["Subject"]="Transaction alert"
    msg["DKIM-Signature"]="d=slice.bank.in; h=from:to:date:subject; b=fixture"
    msg.set_content("<p>UPI account XXXX4784 credited with INR 1.00.</p><p>RRN: 123456789012</p><p>Updated balance: INR 567.89</p>",subtype="html")
    counts=Counter()
    parsed=parse_verified_message(msg.as_bytes(),"owner@gmail.com","noreply@slice.bank.in","test@bank","4784",counts)
    assert parsed["amount_minor"]==100 and parsed["reference"]=="123456789012"
    assert set(parsed)=={"reference","order_reference","amount_minor","sent_at","message_digest"}
    assert parsed["order_reference"] is None
    assert parse_verified_message(msg.as_bytes(),"owner@gmail.com","noreply@slice.bank.in","test@bank","9999",counts) is None
    assert counts=={"receiving_account_mismatch":1}


def test_idle_poll_recovers_credit_after_checkout_expiry(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from checkout.agentic_storage import email_unassigned_credits
    from checkout.email_test_pilot import poll_once
    e=create_engine("sqlite:///"+str(tmp_path/"recovery.db"))
    metadata.create_all(e)
    mid,aid,oid="a"*32,"b"*32,"c"*48
    t=int(time.time())
    with e.begin() as c:
        c.execute(merchants.insert().values(id=mid,name="test",token_hash="d"*64))
        c.execute(accounts.insert().values(id=aid,merchant_id=mid,vpa="test@bank",bank="bank",holder="test",account_cipher="fixture",mobile_cipher="fixture",last4="4784",account_type="PERSONAL"))
        c.execute(email_test_config.insert().values(id=1,account_id=aid,mailbox="owner@gmail.com",sender="noreply@slice.bank.in",credential_cipher="fixture",version="v",status="CONNECTED_MONITORING",last_poll=t-61))
        c.execute(orders.insert().values(id=oid,merchant_id=mid,account_id=aid,amount_minor=100,created=t-200,expires=t-80,status="PENDING"))
        c.execute(email_test_orders.insert().values(order_id=oid,account_id=aid,config_version="v"))
    service=SimpleNamespace(state=SimpleNamespace(engine=e,account_cipher=SimpleNamespace(decrypt=lambda value:b"fixture")))
    monkeypatch.setattr("checkout.email_test_pilot.messages",lambda *a:iter([b"fixture"]))
    monkeypatch.setattr("checkout.email_test_pilot.parse_verified_message",lambda *a:dict(reference="123456789012",order_reference=None,amount_minor=100,sent_at=t-10,message_digest="e"*64))
    assert poll_once(service)==1
    assert poll_once(service)==0
    with e.connect() as c:
        assert c.scalar(select(email_unassigned_credits.c.reference))=="123456789012"
        assert c.scalar(select(email_test_observations.c.order_id)) is None
        assert c.scalar(select(callback_outbox.c.id)) is None
    e.dispose()


def test_rrn_only_first_party_callback_without_order(tmp_path,monkeypatch):
    import json
    from checkout.agentic_storage import email_credit_callbacks, email_unassigned_credits
    from checkout.email_test_pilot import record_unassigned_credit, queue_credit_tests, dispatch_credit_test
    e=create_engine("sqlite:///"+str(tmp_path/"credit-callback.db"))
    metadata.create_all(e)
    monkeypatch.setattr(app.state,"engine",e,raising=False)
    url="https://checkout.disha8-2.thenitishkr.in/api/callbacks/credit"
    monkeypatch.setenv("AGENTIC_TEST_CALLBACK_URL",url)
    monkeypatch.setenv("AGENTIC_CALLBACK_ALLOWED_URLS",url)
    mid,aid="a"*32,"b"*32
    t=int(time.time())
    cfg=dict(id=1,account_id=aid,mailbox="owner@gmail.com",sender="noreply@slice.bank.in",credential_cipher="fixture",version="v",status="CONNECTED_MONITORING")
    parsed=dict(reference="123456789012",order_reference=None,amount_minor=100,sent_at=t,message_digest="e"*64)
    with e.begin() as c:
        c.execute(merchants.insert().values(id=mid,name="test",token_hash="d"*64))
        c.execute(accounts.insert().values(id=aid,merchant_id=mid,vpa="test@bank",bank="bank",holder="test",account_cipher="fixture",mobile_cipher="fixture",last4="4784",account_type="PERSONAL"))
        c.execute(email_test_config.insert().values(**cfg))
        assert record_unassigned_credit(c,cfg,parsed,t)
        assert record_unassigned_credit(c,cfg,{**parsed,"reference":"987654321098","message_digest":"f"*64,"amount_minor":200},t)
        assert record_unassigned_credit(c,cfg,{**parsed,"reference":"111111111111","message_digest":"1"*64,"sent_at":t-86401},t)
        queue_credit_tests(c,cfg,t)
        queue_credit_tests(c,cfg,t)
        job=c.execute(select(email_credit_callbacks)).mappings().one()
        assert job["reference"]==parsed["reference"]
        assert c.scalar(select(orders.c.id)) is None
        assert c.scalar(select(callback_outbox.c.id)) is None
    sent=[]
    def fail_once(row,endpoint):
        sent.append(row)
        raise OSError("fixture")
    monkeypatch.setattr("checkout.email_test_pilot.send_callback",fail_once)
    with e.begin() as c:
        dispatch_credit_test(c,t)
        retry=c.execute(select(email_credit_callbacks)).mappings().one()
        assert retry["attempts"]==1 and retry["delivered_at"] is None
        assert retry["next_retry_at"]==t+5
    client=TestClient(app)
    row=sent[0]
    headers={"Idempotency-Key":row["id"],"X-Disha-Event":row["event_type"],"Content-Type":"application/json"}
    payload=json.loads(row["payload_json"])
    assert payload=={"event_type":"CREDIT_RECEIVED","rrn":parsed["reference"],"amount_minor":100,"currency":"INR","timestamp":t,"order_status":"UNMATCHED","financially_verified":False}
    assert client.post("/api/callbacks/credit",content=row["payload_json"],headers=headers).status_code==204
    assert client.post("/api/callbacks/credit",content=row["payload_json"],headers=headers).status_code==204
    assert client.post("/api/callbacks/credit",content="{}",headers=headers).status_code==404
    assert client.post("/api/callbacks/credit",content=row["payload_json"],headers={**headers,"Idempotency-Key":"cb_"+"0"*44}).status_code==404
    assert client.post("/api/callbacks/credit",content=row["payload_json"],headers={**headers,"X-Disha-Order":"c"*48}).status_code==404
    monkeypatch.setattr("checkout.email_test_pilot.send_callback",lambda row,endpoint:sent.append(row))
    with e.begin() as c:
        dispatch_credit_test(c,t+5)
        dispatch_credit_test(c,t+6)
        assert c.scalar(select(email_credit_callbacks.c.delivered_at))==t+5
        assert c.scalar(select(email_test_observations.c.order_id)) is None
        assert c.scalar(select(evidence_consumption.c.order_id)) is None
    assert len(sent)==2
    e.dispose()


def test_slice_received_alert_with_masked_account_and_table_rrn(monkeypatch):
    # Reproduce the reported Slice wording, with invented payer, RRN and balance.
    # This tests extraction only; real DKIM verification needs the original message.
    from collections import Counter
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify",lambda *a,**k: True)
    msg=EmailMessage()
    msg["From"]="SLICE SMALL FINANCE BANK LIMITED <noreply@slice.bank.in>"
    msg["To"]="owner@gmail.com"
    msg["Date"]=formatdate(usegmt=True)
    msg["Subject"]="Received ₹1 in your slice account"
    msg["DKIM-Signature"]="d=slice.bank.in; h=from:to:date:subject; b=fixture"
    msg.set_content("<p>Hi Test,</p><p>You have received ₹1 via UPI in your slice bank account xx4784. Avl. Bal. ₹999.99</p><table><tr><td>Transaction date</td><td>30-Nov-26</td></tr><tr><td>From</td><td>Test Payer</td></tr><tr><td>RRN</td><td>123456789012</td></tr></table><p>Best,<br>Team slice<br>Digital safety tips</p>",subtype="html")
    counts=Counter()
    parsed=parse_verified_message(msg.as_bytes(),"owner@gmail.com","noreply@slice.bank.in","test@bank","4784",counts)
    assert parsed and parsed["amount_minor"]==100 and parsed["reference"]=="123456789012"
    assert parsed["order_reference"] is None
    assert set(parsed)=={"reference","order_reference","amount_minor","sent_at","message_digest","payer_name"}
    assert parsed["payer_name"]=="Test Payer"
    assert not counts


def test_selected_daace_amounts_and_callback_without_order_reference(tmp_path, monkeypatch):
    import json
    from checkout import agentic_daace
    from checkout.agentic_test_checkout import LOWER, UPPER
    from checkout.email_test_pilot import feed_daace_evidence, finalize_daace, CREDIT_TEST_URL
    from checkout.agentic_storage import daace_instances, daace_certificates, callback_outbox, orders
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import rsa, padding, utils
    key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    key_id = "arn:aws:kms:ap-southeast-2:000000000000:key/00000000-0000-0000-0000-000000000000"
    pss = padding.PSS(mgf=padding.MGF1(hashes.SHA256()),salt_length=32)
    class LocalKMS:
        def sign(self, **args):
            assert args["MessageType"] == "DIGEST" and len(args["Message"])==32
            return dict(Signature=key.sign(args["Message"],pss,utils.Prehashed(hashes.SHA256())),KeyId=key_id,SigningAlgorithm="RSASSA_PSS_SHA_256")
        def verify(self, **args):
            key.public_key().verify(args["Signature"],args["Message"],pss,utils.Prehashed(hashes.SHA256()))
            return dict(SignatureValid=True,KeyId=key_id,SigningAlgorithm="RSASSA_PSS_SHA_256")
    monkeypatch.setenv("AGENTIC_KMS_KEY_ID",key_id)
    monkeypatch.setattr("boto3.client",lambda *args,**kwargs:LocalKMS())
    e=create_engine("sqlite:///"+str(tmp_path/"daace-selected.db"))
    metadata.create_all(e)
    monkeypatch.setattr(app.state,"engine",e,raising=False)
    monkeypatch.setattr(app.state,"owner_token_hash","f"*64,raising=False)
    monkeypatch.setenv("AGENTIC_TEST_AUTO","1")
    monkeypatch.setenv("AGENTIC_TEST_CALLBACK_URL",CREDIT_TEST_URL)
    monkeypatch.setenv("AGENTIC_CALLBACK_ALLOWED_URLS",CREDIT_TEST_URL)
    monkeypatch.setattr("checkout.agentic_test_checkout.MAX_NEW_PER_MINUTE",10)
    mid,aid="a"*32,"b"*32
    cfg=dict(id=1,account_id=aid,mailbox="owner@gmail.com",sender="alert@bank.example",
        credential_cipher="fixture",version="v",status="CONNECTED_MONITORING")
    origin="https://disha8-2.thenitishkr.in"
    with e.begin() as c:
        c.execute(merchants.insert().values(id=mid,name="fixture",token_hash="d"*64))
        c.execute(accounts.insert().values(id=aid,merchant_id=mid,vpa="fixture@example",
            bank="fixture",holder="fixture",account_cipher="fixture",mobile_cipher="fixture",
            last4="0000",account_type="PERSONAL"))
        c.execute(email_test_config.insert().values(**cfg))
    client=TestClient(app,base_url=origin)
    endpoint="/api/agenticcheckouttest"

    # GET without amount is allowed (session init)
    assert client.get(endpoint).status_code==200
    # Invalid amounts rejected
    for bad in ["abc","-1","0","0.5","999999999","1e6",""," "]:
        assert client.get(endpoint+"?amount_minor="+bad).status_code==422, bad
    # Out-of-range amounts rejected
    assert client.get(endpoint+"?amount_minor=99").status_code==422
    assert client.get(endpoint+"?amount_minor=7000001").status_code==422

    assert client.post(endpoint,headers={"origin":origin}).status_code==422
    # Preset and non-preset amounts, including bounds
    seen=set()
    for idx,amount in enumerate([75000,250000,LOWER,50000,100000,150000,200000]):
        url=endpoint+"?amount_minor="+str(amount)
        assert client.get(url).status_code==200
        result=client.post(url,headers={"origin":origin})
        assert result.status_code==200,result.text
        path=result.json()["checkout_path"]
        did=path.rsplit("/",1)[-1]
        assert did not in seen
        seen.add(did)
        assert client.post(url,headers={"origin":origin}).json()["checkout_path"]==path
        assert client.post("/api/daace/"+did+"/signal",json={"event":"copy_successful"}).status_code==202
        with e.connect() as c:
            d=agentic_daace.get_daace(c,did)
            assert d["amount_paise"]==amount
            t=d["first_copy_at"]
        p=dict(reference=str(100000000000+idx),order_reference=None,amount_minor=amount,sent_at=t,
            message_digest="%064x"%(idx+1))
        if idx==0:
            monkeypatch.delenv("AGENTIC_KMS_KEY_ID")
        assert feed_daace_evidence(e,cfg,p,agentic_daace.now())
        if idx==0:
            with e.connect() as c:
                assert agentic_daace.get_daace(c,did)["state"]=="CREDIT_MATCHED"
                assert c.scalar(select(callback_outbox.c.id)) is None
                assert c.scalar(select(daace_certificates.c.id)) is None
            monkeypatch.setenv("AGENTIC_KMS_KEY_ID",key_id)
            assert finalize_daace(e,aid,agentic_daace.now())
        assert not feed_daace_evidence(e,cfg,p,agentic_daace.now())
        observed=client.get("/api/daace/"+did).json()
        assert observed["bank_rrn"]==p["reference"] and observed["terminal"]
        assert observed["certificate_id"]
        with e.connect() as c:
            row=c.execute(select(callback_outbox).where(callback_outbox.c.daace_id==did)).mappings().one()
            payload=json.loads(row["payload_json"])
            assert payload["rrn"]==p["reference"] and payload["financially_verified"] is True
            assert payload["status"] == observed["payment_status"] == "PAID"
            signed_fields = (
                "domain", "schema_version", "certificate_id", "daace_id", "merchant_id",
                "account_id", "amount_paise", "currency", "rrn", "bank_credit_timestamp",
                "collection_duration_seconds", "certified_at", "evidence_digest", "financially_verified",
            )
            canonical = json.dumps(
                {field: payload[field] for field in signed_fields}, sort_keys=True, separators=(",", ":"),
            ).encode()
            assert hashlib.sha256(canonical).hexdigest() == payload["canonical_payload"]
            cert=c.execute(select(daace_certificates).where(daace_certificates.c.daace_id==did)).mappings().one()
            assert payload["certificate_id"]==observed["certificate_id"]==cert["certificate_id"]
            assert payload["evidence_digest"]==p["message_digest"]
            key.public_key().verify(bytes.fromhex(cert["signature"]),bytes.fromhex(cert["canonical_payload"]),pss,utils.Prehashed(hashes.SHA256()))
            assert c.scalar(select(orders.c.id)) is None
        headers={"Idempotency-Key":row["id"],"X-Disha-Order":did,
            "X-Disha-Event":"DAACE_CERTIFIED","Content-Type":"application/json"}
        assert client.post("/api/callbacks/credit",headers=headers,content=row["payload_json"]).status_code==204
        assert client.post("/api/callbacks/credit",headers=headers,content="{}").status_code==404
    # Full daily capacity cannot be allocated after earlier successful credits.
    assert client.get(endpoint+"?amount_minor="+str(UPPER)).status_code==200
    assert client.post(endpoint+"?amount_minor="+str(UPPER),headers={"origin":origin}).status_code==409
    e.dispose()


def test_merchant_bank_history_and_observer_tenant_scope(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from checkout.saas_intel_api import merchant_ledger, merchant_email_observer
    from checkout.agentic_storage import email_unassigned_credits, email_credit_details
    from checkout.email_test_pilot import record_credit_details
    e = create_engine("sqlite:///" + str(tmp_path / "merchant-history.db"))
    metadata.create_all(e)
    t = int(time.time())
    mid, aid, other = "a"*32, "b"*32, "f"*32
    cfg = dict(id=1, account_id=aid, mailbox="fixture@gmail.com",
               sender="noreply@slice.bank.in", credential_cipher="fixture",
               version="v", status="CONNECTED_MONITORING")
    monkeypatch.setattr("checkout.email_test_pilot.dkim.DKIM.verify", lambda *a, **k: True)
    msg = EmailMessage()
    msg["From"] = cfg["sender"]
    msg["To"] = cfg["mailbox"]
    msg["Date"] = formatdate(t, usegmt=True)
    msg["Subject"] = "Received ₹1 in your slice account"
    msg["DKIM-Signature"] = "d=slice.bank.in; h=from:to:date:subject; b=fixture"
    msg.set_content("<p>You have received ₹1 via UPI in your slice bank account xx4784.</p><table><tr><td>Transaction date</td><td>01-Dec-26</td></tr><tr><td>From</td><td>Sample Payer</td></tr><tr><td>RRN</td><td>123456789012</td></tr></table>", subtype="html")
    p = parse_verified_message(msg.as_bytes(), cfg["mailbox"], cfg["sender"], "fixture@bank", "4784")
    assert p["payer_name"] == "Sample Payer"
    with e.begin() as conn:
        conn.execute(merchants.insert(), [dict(id=mid,name="test",token_hash="d"*64),dict(id=other,name="other",token_hash="e"*64)])
        conn.execute(accounts.insert().values(id=aid,merchant_id=mid,vpa="fixture@bank",bank="slice",holder="test",account_cipher="fixture",mobile_cipher="fixture",last4="4784",account_type="PERSONAL"))
        conn.execute(email_test_config.insert().values(**cfg))
        conn.execute(email_unassigned_credits.insert().values(reference=p["reference"], account_id=aid, config_version="v", amount_minor=100,message_digest=p["message_digest"],sent_at=t,observed_at=t))
    record_credit_details(e, cfg, p)
    record_credit_details(e, cfg, p)
    req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(engine=e)))
    ledger = merchant_ledger(req, mid)
    assert ledger["closing_balance_paise"] == 0
    assert len(ledger["entries"]) == 1
    row = ledger["entries"][0]
    assert row["reference"] == "123456789012" and row["payer_name"] == "Sample Payer"
    assert row["timestamp"] == t and row["reconciliation_state"] == "UNMATCHED"
    assert row["record_kind"] == "BANK_CREDIT" and row["rail"] is None
    assert merchant_email_observer(req, mid)["is_configured"]
    assert not merchant_email_observer(req, other)["is_configured"]
    assert merchant_ledger(req, other)["entries"] == []
    with e.connect() as conn:
        assert len(conn.execute(select(email_credit_details)).all()) == 1

"""Genuine email-only pilot, with durable observations and no settlement authority."""
import asyncio
import hashlib
import imaplib
import json
import logging
import os
import re
import secrets
import ssl
import time
from collections import Counter
from decimal import Decimal
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from threading import Lock
from html.parser import HTMLParser
import dkim
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from checkout.agentic_api import ORDER_ID, Token, require_owner, enqueue_callback, callback_endpoint, dispatch_callback, send_callback
from checkout.agentic_storage import accounts, merchants, orders, email_test_config, email_test_orders, email_test_observations, email_unassigned_credits, email_credit_details, email_credit_callbacks, callback_outbox, audit, daace_bank_evidence, daace_certificates
from checkout import agentic_daace
from checkout.agentic_test_checkout import LOWER, UPPER

router = APIRouter(prefix="/api")
log = logging.getLogger(__name__)
HOST = "imap.gmail.com"
EVENT = "EMAIL_CREDIT_OBSERVED"
CREDIT_EVENT = "CREDIT_RECEIVED"
CREDIT_TEST_URL = "https://checkout.disha8-2.thenitishkr.in/api/callbacks/credit"
POLL_LOCK = Lock()
IDLE_POLL_SECONDS = 60


def payment_reference(order_id):
    """Public correlation reference, distinct from the checkout capability."""
    return "D8P" + hashlib.sha256(order_id.encode()).hexdigest()[:32].upper()

class MailboxInput(BaseModel):
    email: str = Field(max_length=254)
    app_password: SecretStr
    receiving_vpa: str = Field(max_length=321)
    bank_sender: str = Field(max_length=254)
    host: str = HOST
    port: int = 993

def owner(request, authorization):
    if not authorization:
        raise HTTPException(401, "Owner bearer authorization required")
    require_owner(request, authorization)

class CreditHTMLText(HTMLParser):
    """Extract visible bank-alert text without executing or fetching HTML."""
    blocks = {"br", "p", "div", "tr", "td", "th", "li", "table", "hr"}
    excluded = {"head", "script", "style", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.suppressed = []

    def handle_starttag(self, tag, attrs):
        if self.suppressed:
            if tag not in {"br", "hr", "img", "input", "meta", "link", "wbr"}:
                self.suppressed.append(tag)
            return
        attributes = dict(attrs)
        if tag in self.excluded or "hidden" in attributes or attributes.get("aria-hidden") == "true" or re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", attributes.get("style") or "", re.I):
            if tag not in {"br", "hr", "img", "input", "meta", "link", "wbr"}:
                self.suppressed.append(tag)
            return
        if tag in self.blocks:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.suppressed:
            if self.suppressed[-1] == tag:
                self.suppressed.pop()
            return
        if tag in self.blocks:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.suppressed:
            self.parts.append(data)


def parse_verified_message(raw, mailbox, sender, vpa, last4, diagnostics=None, *, require_vpa=False):
    """Require aligned DKIM, explicit credit, exact RRN, account and signed date."""
    def reject(reason):
        if diagnostics is not None:
            diagnostics[reason] += 1
        return None
    if len(raw) > 256000:
        return reject("message_too_large")
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        if any(len(msg.get_all(h, [])) != 1 for h in ("From","To","Date","Subject")):
            return reject("header_count")
        if parseaddr(msg["From"])[1].lower()!=sender or parseaddr(msg["To"])[1].lower()!=mailbox:
            return reject("sender_or_recipient_mismatch")
        signatures=msg.get_all("DKIM-Signature", [])
        if not 1<=len(signatures)<=5:
            return reject("signature_count")
        verified=False
        for idx, signature in enumerate(signatures):
            tags = dict((p.split("=",1)[0].strip().lower(),p.split("=",1)[1].strip()) for p in str(signature).split(";") if "=" in p)
            if tags.get("d","").lower()!=sender.rsplit("@",1)[1] or "l" in tags:
                continue
            if not {"from","to","date","subject"}.issubset({x.strip().lower() for x in tags.get("h","").split(":")}):
                continue
            try:
                if dkim.DKIM(raw, timeout=5).verify(idx=idx):
                    verified=True
                    break
            except Exception:
                continue
        if not verified:
            return reject("bank_signature_not_verified")
        date=parsedate_to_datetime(str(msg["Date"]))
        if date.tzinfo is None:
            return reject("invalid_date")
        part=msg.get_body(preferencelist=("plain","html")) if msg.is_multipart() else msg
        if part is None or part.get_content_type() not in {"text/plain","text/html"}:
            return reject("unsupported_body")
        body=part.get_content()
        if not isinstance(body,str) or len(body)>32000:
            return reject("invalid_body")
        if part.get_content_type()=="text/html":
            parser=CreditHTMLText()
            parser.feed(body)
            parser.close()
            body="".join(parser.parts)
        text=str(msg["Subject"])+"\n"+body
        if not re.search(r"\bUPI\b",text,re.I) or re.search(r"\b(debited|debit|failed|reversed|refund|declined)\b",text,re.I):
            return reject("not_credit")
        pairs=re.findall(r"(?:\bcredited\b|\breceived\b)\s*(?:with|by|of|:|-)?\s*(?:INR|Rs\.?|₹)\s*([0-9]+(?:\.[0-9]{1,2})?)|(?:INR|Rs\.?|₹)\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:has been |was )?(?:credited|received)\b",text,re.I)
        amounts={int(Decimal(a or b)*100) for a,b in pairs}
        refs=set(re.findall(r"\b(?:UTR|RRN|UPI Ref(?:erence)?)(?:\s*(?:No\.?|ID|#|\(UTR\)|is|:|-))*\s*([0-9]{12})\b",text,re.I))
        if len(amounts)!=1:
            return reject("credit_amount_missing_or_ambiguous")
        if len(refs)!=1:
            return reject("rrn_missing_or_ambiguous")
        recipient=re.search(r"(?:credited\s+to|credit\s+to|receiving\s+VPA|payee\s+VPA|recipient\s+VPA)\s*[:=]?\s*"+re.escape(vpa)+r"(?![A-Za-z0-9@._-])",text,re.I)
        masked=re.search(r"\b(?:a/c|account)(?:\s+(?:no\.?|number|ending(?:\s+in)?))?\s*[:=]?\s*[xX*]{2,}"+re.escape(last4)+r"\b",text,re.I) if re.fullmatch(r"[0-9]{4}",last4 or "") else None
        if not recipient and (require_vpa or not masked):
            return reject("receiving_account_mismatch")
        order_refs = {x.upper() for x in re.findall(r"\b(?:remarks?|transaction note|payment note|payment reference|merchant reference|order reference)\s*[:=]\s*(D8P[0-9a-f]{32})\b",body,re.I)}
        if len(order_refs)>1:
            return reject("ambiguous_order_reference")
        result = dict(reference=next(iter(refs)),order_reference=next(iter(order_refs),None),amount_minor=next(iter(amounts)),sent_at=int(date.timestamp()),message_digest=hashlib.sha256(raw).hexdigest())
        if require_vpa:
            pattern = re.escape(agentic_daace.DAACE_ID_PREFIX) + r"[0-9A-F]{" + str(agentic_daace.DAACE_ID_HEX_BYTES * 2) + "}"
            daace_refs = {value.upper() for value in re.findall(
                r"\b(?:remarks?|transaction note|payment note|merchant reference|order reference)\s*[:=]\s*(" +
                pattern + r")(?![0-9A-Za-z-])", body, re.I,
            )}
            if len(daace_refs) > 1 or (daace_refs and order_refs):
                return reject("ambiguous_order_reference")
            result["daace_reference"] = next(iter(daace_refs), None)
        # Slice's signed body contains a payer field immediately preceding RRN.
        # Do not confuse the bank's RFC822 From header with the payer.
        names = {" ".join(x.split()) for x in re.findall(
            r"\bFrom\s*:?\s+([^\r\n<>]{1,150}?)\s+RRN\b", body, re.I)}
        if sender.rsplit("@", 1)[1] == "slice.bank.in" and len(names) == 1:
            name = next(iter(names))
            if name and all(ch.isalpha() or ch in " .'-" for ch in name):
                result["payer_name"] = name
        return result
    except Exception:
        return reject("parse_error")

def connect(mailbox,password):
    c=imaplib.IMAP4_SSL(HOST,993,ssl_context=ssl.create_default_context(),timeout=12)
    try:
        c.login(mailbox,password)
        if c.select("INBOX",readonly=True)[0]!="OK":
            raise OSError("Inbox unavailable")
        return c
    except Exception:
        try:
            c.logout()
        except Exception:
            pass
        raise


def idle_wait(mailbox, password, sender, timeout_seconds=300):
    """Event-driven IMAP IDLE wait for new bank-alert messages.

    Holds an IMAP IDLE connection open so the server pushes untagged
    responses when new messages arrive, eliminating repeated mailbox scans.
    Returns True if a new-message indication was received, False on timeout
    or if IDLE is not supported. Falls back to bounded polling by the caller.
    """
    c = None
    try:
        c = connect(mailbox, password)
        # Send IDLE and wait for server to acknowledge the idle state.
        typ, data = c._simple_command("IDLE")
        if typ != "CONTINUATION":
            return False
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            remaining = deadline - time.time()
            if remaining <= 0:
                break
            # Wait up to the remaining time for an untagged response.
            c.settimeout(min(30, remaining))
            try:
                line = c.file.readline()
            except Exception:
                break
            if not line:
                break
            line = line.decode(errors="replace").strip()
            if line.startswith("* ") and ("EXISTS" in line.upper() or "RECENT" in line.upper()):
                return True
            if line.upper() in ("BYE", "LOGOUT", "PREAUTH"):
                break
        # Tell the server to end the IDLE state.
        try:
            c.send(b"DONE\r\n")
            c.file.readline()
        except Exception:
            pass
        return False
    except Exception:
        return False
    finally:
        if c is not None:
            try:
                c.logout()
            except Exception:
                pass


def messages(mailbox,password,sender):
    with connect(mailbox,password) as c:
        # Search the configured bank sender, not guessed subject wording.
        if not re.fullmatch(r"[a-z0-9._+%-]+@[a-z0-9.-]+\.[a-z]{2,}",sender):
            raise ValueError("Invalid configured sender")
        status,data=c.uid("search",None,"FROM",'"'+sender+'"')
        if status!="OK":
            raise OSError("Mailbox search failed")
        for uid in reversed(data[0].split()[-20:]):
            status,sizes=c.uid("fetch",uid,"(RFC822.SIZE)")
            if status!="OK":
                continue
            size=re.search(rb"RFC822.SIZE (\d+)",b" ".join(x for x in sizes if isinstance(x,bytes)))
            if not size or int(size.group(1))>256000:
                continue
            status,parts=c.uid("fetch",uid,"(BODY.PEEK[])")
            if status=="OK":
                for item in parts:
                    if isinstance(item,tuple) and isinstance(item[1],bytes):
                        yield item[1]

def record_unassigned_credit(conn,cfg,parsed,now):
    """Keep authentic bank credits visible to the owner, not to arbitrary orders."""
    if parsed.get("order_reference") is not None or parsed["amount_minor"]<=0 or parsed["sent_at"]>now:
        return False
    account=conn.execute(select(accounts.c.id).where(accounts.c.id==cfg["account_id"]).with_for_update()).first()
    live=conn.execute(select(email_test_config.c.version).where(email_test_config.c.id==1).with_for_update()).scalar_one_or_none()
    if not account or live!=cfg["version"]:
        return False
    if conn.scalar(select(email_test_observations.c.reference).where(email_test_observations.c.reference==parsed["reference"])):
        return False
    if conn.scalar(select(daace_bank_evidence.c.id).where(daace_bank_evidence.c.rrn==parsed["reference"],daace_bank_evidence.c.consumed.is_(True))):
        return False
    try:
        with conn.begin_nested():
            conn.execute(email_unassigned_credits.insert().values(
                reference=parsed["reference"],account_id=cfg["account_id"],config_version=cfg["version"],
                amount_minor=parsed["amount_minor"],message_digest=parsed["message_digest"],
                sent_at=parsed["sent_at"],observed_at=now))
    except IntegrityError:
        return False
    return True


def credit_payload(credit):
    """Stable account-level notification: no balance, checkout ID or settlement claim."""
    return json.dumps({"event_type":CREDIT_EVENT,"rrn":credit["reference"],
                       "amount_minor":credit["amount_minor"],"currency":"INR",
                       "timestamp":credit["sent_at"],"order_status":"UNMATCHED",
                       "financially_verified":False},sort_keys=True)


def queue_credit_tests(conn,cfg,now):
    """Recover recent genuine ₹1 credits for the configured test account only."""
    destination=os.getenv("AGENTIC_TEST_CALLBACK_URL","").strip()
    if destination!=CREDIT_TEST_URL:
        return
    try:
        callback_endpoint(destination)
    except ValueError:
        return
    live=conn.execute(select(email_test_config).where(email_test_config.c.id==1).with_for_update()).mappings().first()
    if not live or live["version"]!=cfg["version"]:
        return
    rows=conn.execute(select(email_unassigned_credits).where(
        email_unassigned_credits.c.account_id==live["account_id"],
        email_unassigned_credits.c.config_version==live["version"],
        email_unassigned_credits.c.amount_minor==100,
        email_unassigned_credits.c.sent_at>=now-86400,
        email_unassigned_credits.c.sent_at<=now,
        ~select(email_credit_callbacks.c.reference).where(
            email_credit_callbacks.c.reference==email_unassigned_credits.c.reference).exists()
    ).order_by(email_unassigned_credits.c.sent_at).limit(20)).mappings().all()
    for credit in rows:
        try:
            with conn.begin_nested():
                conn.execute(email_credit_callbacks.insert().values(
                    reference=credit["reference"],id="cb_"+secrets.token_hex(22),
                    created_at=now,next_retry_at=now))
        except IntegrityError:
            continue


def dispatch_credit_test(conn,now):
    job=conn.execute(select(email_credit_callbacks).where(
        email_credit_callbacks.c.delivered_at.is_(None),
        email_credit_callbacks.c.dead_lettered_at.is_(None),
        email_credit_callbacks.c.next_retry_at<=now
    ).order_by(email_credit_callbacks.c.next_retry_at).limit(1).with_for_update(skip_locked=True)).mappings().first()
    if not job:
        return
    credit=conn.execute(select(email_unassigned_credits).where(
        email_unassigned_credits.c.reference==job["reference"])).mappings().first()
    cfg=conn.execute(select(email_test_config).where(email_test_config.c.id==1)).mappings().first()
    attempts=job["attempts"]+1
    values={"attempts":attempts}
    try:
        destination=os.getenv("AGENTIC_TEST_CALLBACK_URL","").strip()
        if destination!=CREDIT_TEST_URL or not credit or not cfg or credit["account_id"]!=cfg["account_id"] or credit["config_version"]!=cfg["version"] or credit["amount_minor"]!=100:
            raise ValueError("Credit test no longer authorized")
        send_callback({"id":job["id"],"event_type":CREDIT_EVENT,"order_id":"",
                       "payload_json":credit_payload(credit)},callback_endpoint(destination))
    except ValueError:
        values["dead_lettered_at"]=now
    except Exception:
        if attempts>=10:
            values["dead_lettered_at"]=now
        else:
            values["next_retry_at"]=now+min(5*2**(attempts-1),300)
    else:
        values["delivered_at"]=now
    conn.execute(email_credit_callbacks.update().where(email_credit_callbacks.c.reference==job["reference"]).values(**values))
    log.info("Credit test callback %s", "delivered" if "delivered_at" in values else "failed" if "dead_lettered_at" in values else "retry")


def match_observation(conn,cfg,parsed,now):
    account=conn.execute(select(accounts).where(accounts.c.id==cfg["account_id"]).with_for_update()).mappings().first()
    live=conn.execute(select(email_test_config).where(email_test_config.c.id==1).with_for_update()).mappings().first()
    if not account or not live or live["version"]!=cfg["version"] or parsed["amount_minor"] < LOWER or parsed["amount_minor"] > UPPER or parsed["sent_at"]>now:
        return False
    if not re.fullmatch(r"D8P[0-9A-F]{32}", (parsed.get("order_reference") or "")):
        return False
    candidates=conn.execute(select(orders).join(email_test_orders,email_test_orders.c.order_id==orders.c.id).where(
        orders.c.account_id==account["id"],orders.c.merchant_id==account["merchant_id"],
        email_test_orders.c.account_id==account["id"],email_test_orders.c.config_version==cfg["version"],
        orders.c.amount_minor==parsed["amount_minor"],orders.c.created<=parsed["sent_at"],
        orders.c.expires>=parsed["sent_at"],orders.c.status.in_(["AWAITING_PAYMENT","PENDING"])).with_for_update()).mappings().all()
    rows=[row for row in candidates if payment_reference(row["id"])==parsed["order_reference"]]
    if len(rows)!=1:
        return False
    order=rows[0]
    fields={k:v for k,v in parsed.items() if k != 'payer_name'}
    try:
        with conn.begin_nested():
            conn.execute(email_test_observations.insert().values(order_id=order["id"],account_id=account["id"],observed_at=now,**fields))
    except IntegrityError:
        return False
    conn.execute(audit.insert().values(merchant_id=order["merchant_id"],order_id=order["id"],event=EVENT,created=now))
    url=conn.scalar(select(merchants.c.callback_url).where(merchants.c.id==order["merchant_id"]))
    if not url:
        url=os.getenv("AGENTIC_TEST_CALLBACK_URL", "").strip()
    if url:
        try:
            callback_endpoint(url)
        except ValueError:
            pass
        else:
            enqueue_callback(conn,order["id"],order["merchant_id"],url,EVENT,{"order_id":order["id"],"amount_minor":parsed["amount_minor"],"rrn":parsed["reference"],"reference":parsed["reference"],"payment_reference":payment_reference(order["id"]),"financially_verified":False,"status":"PENDING"},now)
    return True


def finalize_daace(engine, account_id, now, *, expected_daace=None, merchant_destination_only=False):
    """Retry durable matched observations, then atomically certify, enqueue and close."""
    with engine.begin() as conn:
        agentic_daace._lock_account(conn, account_id)
        owner = agentic_daace.active_owner(conn, account_id)
        if not owner or (expected_daace is not None and owner != expected_daace):
            return False
        instance = agentic_daace.get_daace(conn, owner)
        if not instance or instance["state"] != "CREDIT_MATCHED":
            return False
        destination = conn.scalar(select(merchants.c.callback_url).where(merchants.c.id == instance["merchant_id"]))
        if not destination and not merchant_destination_only:
            destination = os.getenv("AGENTIC_TEST_CALLBACK_URL", "").strip()
        try:
            callback_endpoint(destination)
        except ValueError:
            log.error("DAACE callback destination unavailable; matched credit retained for retry")
            return False
        try:
            cert = agentic_daace.certify_daace(conn, daace_id=owner)
        except agentic_daace.DaaceError:
            log.error("DAACE KMS signing unavailable; matched credit retained for retry")
            return False
        verification = agentic_daace.get_payment_verification_result(conn, owner)
        if not verification["financially_verified"] or verification["payment_status"] != "PAID":
            raise agentic_daace.DaaceError("Certified callback requires a verified payment")
        enqueue_callback(conn, None, instance["merchant_id"], destination,
            "DAACE_CERTIFIED", {
                **cert, "domain": "DISHA8.2:DAACE:BANK_CREDIT_OBSERVATION",
                "merchant_id": verification["merchant_id"], "account_id": verification["account_id"],
                "amount_minor": cert["amount_paise"], "status": verification["payment_status"],
            }, now, daace_id=owner)
        agentic_daace.close_daace(conn, daace_id=owner, terminal_state="CLOSED")
        return True


def feed_daace_evidence(engine, cfg, parsed, now):
    """Persist a bank-authenticated match before attempting KMS certification."""
    with engine.begin() as conn:
        agentic_daace._lock_account(conn, cfg["account_id"])
        live = conn.execute(select(email_test_config).where(email_test_config.c.id==1)).mappings().first()
        if not live or live["version"] != cfg["version"] or live["account_id"] != cfg["account_id"]:
            return False
        ev = agentic_daace.ingest_bank_evidence(
            conn, event_id=parsed["message_digest"], account_id=cfg["account_id"],
            amount_paise=parsed["amount_minor"], currency="INR", rrn=parsed["reference"],
            bank_credit_timestamp=parsed["sent_at"], observer_ingestion_timestamp=now,
            evidence_digest=parsed["message_digest"],
        )
        if ev.get("state") == "duplicate":
            return False
        match = agentic_daace.attempt_deterministic_match(conn, ev["evidence_id"])
        if not match:
            return False
    finalize_daace(engine, cfg["account_id"], now)
    return True

def record_credit_details(engine, cfg, parsed):
    """Enrich existing evidence by its exact signed-message digest, without altering payment state."""
    if not parsed.get("payer_name"):
        return
    try:
        with engine.begin() as conn:
            live = conn.execute(select(email_test_config.c.version, email_test_config.c.account_id)
                .where(email_test_config.c.id == 1)).first()
            if not live or live.version != cfg["version"] or live.account_id != cfg["account_id"]:
                return
            if conn.scalar(select(email_credit_details.c.message_digest).where(
                email_credit_details.c.message_digest == parsed["message_digest"])) is None:
                conn.execute(email_credit_details.insert().values(
                    message_digest=parsed["message_digest"], account_id=cfg["account_id"],
                    reference=parsed["reference"], payer_name=parsed["payer_name"]))
    except IntegrityError:
        pass
    except SQLAlchemyError:
        log.warning("Bank credit display metadata unavailable")


def poll_once(app, check_mailbox=False, report=None):
    if not POLL_LOCK.acquire(blocking=False):
        if report is not None:
            report.update(status="POLL_BUSY", counts={})
        return 0
    try:
        engine=app.state.engine
        with engine.connect() as conn:
            cfg=conn.execute(select(email_test_config).where(email_test_config.c.id==1)).mappings().first()
            if not cfg:
                if report is not None:
                    report.update(status="NOT_CONFIGURED",counts={})
                return 0
            acc=conn.execute(select(accounts).where(accounts.c.id==cfg["account_id"])).mappings().first()
            if not acc:
                if report is not None:
                    report.update(status="RECEIVING_ACCOUNT_NOT_FOUND",counts={})
                return 0
            active=conn.scalar(select(orders.c.id).join(email_test_orders,email_test_orders.c.order_id==orders.c.id).where(email_test_orders.c.config_version==cfg["version"],orders.c.expires>int(time.time()),orders.c.status.in_(["AWAITING_PAYMENT","PENDING"]),~select(email_test_observations.c.order_id).where(email_test_observations.c.order_id==orders.c.id).exists()).limit(1))
            daace_active=agentic_daace.active_owner(conn,cfg["account_id"])
        count=0
        idle_latency_ms=None
        if daace_active:
            finalize_daace(engine,cfg["account_id"],int(time.time()))
        if active or daace_active or check_mailbox or int(time.time())-(cfg["last_poll"] or 0)>=IDLE_POLL_SECONDS:
            status="CONNECTED_MONITORING"
            diagnostics=Counter()
            try:
                pwd=app.state.account_cipher.decrypt(cfg["credential_cipher"].encode()).decode()
                # H01: event-driven IMAP IDLE first, bounded polling fallback.
                idle_started=int(time.time())
                idled=idle_wait(cfg["mailbox"],pwd,cfg["sender"],timeout_seconds=max(10,min(300,IDLE_POLL_SECONDS)))
                idle_latency_ms=int((int(time.time())-idle_started)*1000)
                if idled:
                    # Server pushed a new-message indication; fetch and process.
                    for raw in messages(cfg["mailbox"],pwd,cfg["sender"]):
                        diagnostics["scanned"]+=1
                        p=parse_verified_message(raw,cfg["mailbox"],cfg["sender"],acc["vpa"],acc["last4"],diagnostics)
                        if p:
                            diagnostics["authenticated_credit"]+=1
                            record_credit_details(engine, cfg, p)
                            if daace_active and feed_daace_evidence(engine,cfg,p,int(time.time())):
                                count+=1
                                continue
                            with engine.begin() as conn:
                                if p["order_reference"] is None:
                                    count+=int(record_unassigned_credit(conn,cfg,p,int(time.time())))
                                elif active and not daace_active:
                                    count+=int(match_observation(conn,cfg,p,int(time.time())))
                else:
                    # IDLE timed out or unavailable: bounded polling fallback.
                    # Only scan the most recent messages from the bank sender.
                    for raw in messages(cfg["mailbox"],pwd,cfg["sender"]):
                        diagnostics["scanned"]+=1
                        p=parse_verified_message(raw,cfg["mailbox"],cfg["sender"],acc["vpa"],acc["last4"],diagnostics)
                        if p:
                            diagnostics["authenticated_credit"]+=1
                            record_credit_details(engine, cfg, p)
                            if daace_active and feed_daace_evidence(engine,cfg,p,int(time.time())):
                                count+=1
                                continue
                            with engine.begin() as conn:
                                if p["order_reference"] is None:
                                    count+=int(record_unassigned_credit(conn,cfg,p,int(time.time())))
                                elif active and not daace_active:
                                    count+=int(match_observation(conn,cfg,p,int(time.time())))
            except Exception:
                status="POLL_FAILED"
                log.warning("Email observation polling failed")
            # Only aggregate rejection counts; never log raw messages, RRN or balances.
            if report is not None:
                report.update(status=status,counts=dict(diagnostics),idle_latency_ms=idle_latency_ms)
            if check_mailbox or count or status=="POLL_FAILED":
                log.warning("Email observer scan status=%s new=%d counts=%s",status,count,dict(diagnostics))
            with engine.begin() as conn:
                conn.execute(email_test_config.update().where(email_test_config.c.id==1,email_test_config.c.version==cfg["version"]).values(status=status,last_poll=int(time.time())))
        with engine.begin() as conn:
            queue_credit_tests(conn,cfg,int(time.time()))
        with engine.begin() as conn:
            dispatch_credit_test(conn,int(time.time()))
        with engine.begin() as conn:
            row=conn.execute(select(callback_outbox).where(callback_outbox.c.event_type.in_((EVENT,"DAACE_CREDIT_OBSERVED","DAACE_CERTIFIED")),callback_outbox.c.delivered_at.is_(None),callback_outbox.c.dead_lettered_at.is_(None),callback_outbox.c.next_retry_at<=int(time.time())).limit(1).with_for_update(skip_locked=True)).mappings().first()
            if row:
                dispatch_callback(conn,row,int(time.time()))
        return count
    finally:
        POLL_LOCK.release()

async def poll_loop(app,stopped):
    while not stopped.is_set():
        try:
            await asyncio.to_thread(poll_once,app)
        except Exception:
            log.warning("Email observation worker failed")
        try:
            await asyncio.wait_for(stopped.wait(),timeout=5)
        except TimeoutError:
            pass

@router.post("/superadmin/email-observer/configure")
def configure_mailbox(request:Request,body:MailboxInput,authorization:Token=None):
    owner(request,authorization)
    mailbox=body.email.strip().lower()
    sender=body.bank_sender.strip().lower()
    vpa=body.receiving_vpa.strip().lower()
    password=body.app_password.get_secret_value().replace(" ","")
    if body.host!=HOST or body.port!=993 or not re.fullmatch(r"[a-z0-9._+%-]+@gmail\.com",mailbox) or not re.fullmatch(r"[a-z0-9._+%-]+@[a-z0-9.-]+\.[a-z]{2,}",sender) or sender.endswith("@gmail.com") or not re.fullmatch(r"[A-Za-z0-9]{16}",password):
        raise HTTPException(422,"Use Gmail, exact bank alert sender and a Google App Password")
    with request.app.state.engine.connect() as conn:
        acc=conn.execute(select(accounts).where(accounts.c.vpa==vpa)).mappings().first()
    if not acc:
        raise HTTPException(404,"Registered receiving account not found")
    try:
        with connect(mailbox,password):
            pass
    except Exception:
        raise HTTPException(400,"Gmail authorization failed")
    with request.app.state.engine.begin() as conn:
        conn.execute(select(accounts.c.id).where(accounts.c.id==acc["id"]).with_for_update())
        old=conn.execute(select(email_test_config).where(email_test_config.c.id==1).with_for_update()).mappings().first()
        if conn.scalar(select(orders.c.id).join(email_test_orders,email_test_orders.c.order_id==orders.c.id).where(orders.c.expires>int(time.time()),orders.c.status.in_(["AWAITING_PAYMENT","PENDING"])).limit(1)):
            raise HTTPException(409,"Wait for active email test to expire")
        values=dict(account_id=acc["id"],mailbox=mailbox,sender=sender,credential_cipher=request.app.state.account_cipher.encrypt(password.encode()).decode(),version=secrets.token_hex(32),status="CONNECTED_MONITORING",last_poll=None)
        if old:
            conn.execute(email_test_config.update().where(email_test_config.c.id==1).values(**values))
        else:
            conn.execute(email_test_config.insert().values(id=1,**values))
    return {"success":True,"status":"CONNECTED_MONITORING","financially_verified":False}

@router.get("/superadmin/email-observer/status")
def mailbox_status(request:Request,authorization:Token=None):
    owner(request,authorization)
    with request.app.state.engine.connect() as conn:
        cfg=conn.execute(select(email_test_config).where(email_test_config.c.id==1)).mappings().first()
        recent=[]
        vpa=None
        if cfg:
            vpa=conn.scalar(select(accounts.c.vpa).where(accounts.c.id==cfg["account_id"]))
            recent=[dict(utr_rrn=x["reference"],rrn=x["reference"],amount_minor=x["amount_minor"],timestamp=x["observed_at"],sender=cfg["sender"],recipient_vpa=vpa,evidence_classification="SUPPORTING_EVIDENCE_ONLY") for x in conn.execute(select(email_test_observations).where(email_test_observations.c.account_id==cfg["account_id"]).order_by(email_test_observations.c.observed_at.desc()).limit(20)).mappings()]
            recent.extend(dict(utr_rrn=x["reference"],rrn=x["reference"],amount_minor=x["amount_minor"],timestamp=x["observed_at"],sender=cfg["sender"],recipient_vpa=vpa,evidence_classification="UNASSIGNED_BANK_CREDIT") for x in conn.execute(select(email_unassigned_credits).where(email_unassigned_credits.c.account_id==cfg["account_id"],email_unassigned_credits.c.config_version==cfg["version"]).order_by(email_unassigned_credits.c.observed_at.desc()).limit(20)).mappings())
            recent=sorted(recent,key=lambda x:x["timestamp"],reverse=True)[:20]
            for item in recent:
                if item["evidence_classification"]=="UNASSIGNED_BANK_CREDIT":
                    job=conn.execute(select(email_credit_callbacks).where(email_credit_callbacks.c.reference==item["rrn"])).mappings().first()
                    item["callback_status"]="NOT_QUEUED" if not job else "DELIVERED" if job["delivered_at"] is not None else "FAILED" if job["dead_lettered_at"] is not None else "PENDING"
        return {"config":{"status":cfg["status"] if cfg else "NOT_CONFIGURED","is_configured":bool(cfg),"authorized_email":cfg["mailbox"] if cfg else None,"bank_sender":cfg["sender"] if cfg else None,"receiving_vpa":vpa,"last_sync_timestamp":cfg["last_poll"] if cfg else None,"observed_messages_count":len(recent),"provider":"Gmail IMAP read-only access","can_declare_settlement":False},"recent_observations":recent,"active_1inr_sessions":[]}

@router.post("/superadmin/email-observer/poll")
def manual_poll(request:Request,authorization:Token=None):
    owner(request,authorization)
    report={}
    count=poll_once(request.app,check_mailbox=True,report=report)
    return {"new_observations_found":count,"scan":report,**mailbox_status(request,authorization)}

@router.post("/callbacks/credit", status_code=204)
async def receive_checkout_callback(request: Request):
    """Acknowledge only our own durable exact-match event; no settlement writes."""
    destination = os.getenv("AGENTIC_TEST_CALLBACK_URL", "").strip()
    if destination != "https://checkout.disha8-2.thenitishkr.in/api/callbacks/credit":
        raise HTTPException(404, "Callback unavailable")
    try:
        callback_endpoint(destination)
    except ValueError:
        raise HTTPException(404, "Callback unavailable")
    callback_id = request.headers.get("Idempotency-Key", "")
    order_id = request.headers.get("X-Disha-Order", "")
    event_type=request.headers.get("X-Disha-Event")
    if (not re.fullmatch(r"cb_[0-9a-f]{44}", callback_id)
            or event_type not in {EVENT,CREDIT_EVENT,"DAACE_CREDIT_OBSERVED","DAACE_CERTIFIED"}
            or (event_type in {"DAACE_CREDIT_OBSERVED","DAACE_CERTIFIED"} and not re.fullmatch(r"daace_[0-9a-f]{40}",order_id))
            or (event_type==EVENT and not ORDER_ID.fullmatch(order_id))
            or (event_type==CREDIT_EVENT and order_id)
            or request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json"):
        raise HTTPException(404, "Callback unavailable")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "Callback too large")
        body.extend(chunk)
    with request.app.state.engine.connect() as conn:
        if event_type in {"DAACE_CREDIT_OBSERVED","DAACE_CERTIFIED"}:
            row=conn.execute(select(callback_outbox).where(callback_outbox.c.id==callback_id,
                callback_outbox.c.daace_id==order_id,callback_outbox.c.event_type==event_type,
                callback_outbox.c.callback_url==destination,callback_outbox.c.dead_lettered_at.is_(None))).mappings().first()
            instance=agentic_daace.get_daace(conn,order_id)
            if not row or not instance or not instance["amount_matched"] or not instance["bank_rrn"] or not row["payload_json"] or not secrets.compare_digest(row["payload_json"].encode(),bytes(body)):
                raise HTTPException(404,"Callback unavailable")
            if event_type=="DAACE_CERTIFIED":
                cert=conn.execute(select(daace_certificates).where(daace_certificates.c.daace_id==order_id)).mappings().one_or_none()
                if not cert or not instance["terminal"] or instance["certificate_id"]!=cert["certificate_id"] or json.loads(row["payload_json"]).get("signature")!=cert["signature"]:
                    raise HTTPException(404,"Callback unavailable")
            return Response(status_code=204)
        if event_type==CREDIT_EVENT:
            job=conn.execute(select(email_credit_callbacks).where(
                email_credit_callbacks.c.id==callback_id,
                email_credit_callbacks.c.dead_lettered_at.is_(None))).mappings().first()
            credit=conn.execute(select(email_unassigned_credits).where(
                email_unassigned_credits.c.reference==job["reference"])).mappings().first() if job else None
            cfg=conn.execute(select(email_test_config).where(email_test_config.c.id==1)).mappings().first()
            if (not credit or not cfg or credit["account_id"]!=cfg["account_id"]
                    or credit["config_version"]!=cfg["version"] or credit["amount_minor"]!=100
                    or not secrets.compare_digest(credit_payload(credit).encode(),bytes(body))):
                raise HTTPException(404,"Callback unavailable")
            return Response(status_code=204)
        row = conn.execute(select(callback_outbox).where(
            callback_outbox.c.id == callback_id,
            callback_outbox.c.order_id == order_id,
            callback_outbox.c.event_type == EVENT,
            callback_outbox.c.callback_url == destination,
            callback_outbox.c.dead_lettered_at.is_(None),
        )).mappings().first()
        obs = conn.execute(select(email_test_observations.c.order_id).where(
            email_test_observations.c.order_id == order_id,
            email_test_observations.c.order_reference == payment_reference(order_id),
        )).first()
        if (not row or not obs or not row["payload_json"]
                or not secrets.compare_digest(row["payload_json"].encode(), bytes(body))):
            raise HTTPException(404, "Callback unavailable")
    return Response(status_code=204)


@router.get("/checkout/{order_id}/email-observation")
def browser_observation(request:Request,order_id:str):
    if not ORDER_ID.fullmatch(order_id):
        raise HTTPException(404,"Order not found")
    with request.app.state.engine.connect() as conn:
        test=conn.execute(select(orders.c.expires).join(email_test_orders,email_test_orders.c.order_id==orders.c.id).where(orders.c.id==order_id)).first()
        if not test:
            raise HTTPException(404,"Email test not found")
        obs=conn.execute(select(email_test_observations).where(email_test_observations.c.order_id==order_id,email_test_observations.c.order_reference==payment_reference(order_id))).mappings().first()
    return {"order_id":order_id,"payment_reference":payment_reference(order_id),"event":EVENT if obs else "PENDING","observed":bool(obs),"financially_verified":False,"expired":not obs and test.expires<=int(time.time()),"rrn":obs["reference"] if obs else None,"reference":obs["reference"] if obs else None,"amount_minor":obs["amount_minor"] if obs else None,"observed_at":obs["observed_at"] if obs else None}

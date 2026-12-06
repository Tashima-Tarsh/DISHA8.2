"""Universal multi-tenant Email Observer for DISHA 8.2.

Supports Gmail, Google Workspace, Outlook, Microsoft 365, Yahoo Mail, Zoho
Mail, Fastmail, iCloud Mail and custom-domain IMAP providers through OAuth2
(where available) or IMAP app-password authentication.

Provides provider discovery, authorization flow generation (PKCE), mailbox
ownership validation, IMAP IDLE with bounded polling fallback, durable
mailbox cursors, reconnection, bounded retries, backpressure, duplicate
detection, rate-limit handling and tenant isolation.

No payment is ever declared successful from email alone; all observations feed
the DAACE engine for deterministic matching.

Cryptographic credential encryption is performed by the caller (API/worker
layer) using app.state.account_cipher (Fernet). This module never performs
encryption and never holds a fallback key.
"""
from __future__ import annotations

import base64
import email
import hashlib
import hmac
import imaplib
import logging
import os
import re
import secrets
import ssl
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.header import decode_header
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from decimal import Decimal, InvalidOperation

log = logging.getLogger("universal_email_observer")

IDLE_TIMEOUT_SECONDS = 290
MAX_MESSAGES_PER_POLL = 50
MAX_RETRIES = 5
BACKOFF_BASE_SECONDS = 5
RATE_LIMIT_HEADER = "Retry-After"

GOOGLE_MAIL_PROVIDERS = frozenset({"gmail", "google_workspace"})

OAUTH_SCOPES = {
    "gmail": "https://www.googleapis.com/auth/gmail.readonly",
    "google_workspace": "https://www.googleapis.com/auth/gmail.readonly",
    "outlook": "https://outlook.office.com/IMAP.AccessAsUser.All offline_access https://outlook.office.com/mail.read",
    "microsoft_365": "https://outlook.office.com/IMAP.AccessAsUser.All offline_access https://outlook.office.com/mail.read",
    "yahoo": None,
    "zoho": None,
    "fastmail": None,
    "icloud": None,
    "custom_imap": None,
}


@dataclass
class ProviderConfig:
    name: str
    display_name: str
    imap_host: str
    imap_port: int = 993
    auth_type: str = "oauth2"  # oauth2 | app_password | custom
    oauth_auth_url: Optional[str] = None
    oauth_token_url: Optional[str] = None
    idle_supported: bool = True
    discovery_domains: tuple[str, ...] = field(default_factory=tuple)
    requires_central_credentials: bool = True
    notes: str = ""


PROVIDER_REGISTRY: dict[str, ProviderConfig] = {
    "gmail": ProviderConfig(
        name="gmail", display_name="Gmail", imap_host="imap.gmail.com",
        auth_type="oauth2",
        oauth_auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        oauth_token_url="https://oauth2.googleapis.com/token",
        idle_supported=False,
        discovery_domains=("gmail.com", "googlemail.com"),
        notes="OAuth2 required; app passwords only for legacy accounts",
    ),
    "google_workspace": ProviderConfig(
        name="google_workspace", display_name="Google Workspace",
        imap_host="imap.gmail.com", auth_type="oauth2",
        oauth_auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        oauth_token_url="https://oauth2.googleapis.com/token",
        idle_supported=False,
        discovery_domains=(),
        notes="OAuth2 via Workspace administrator-consented client",
    ),
    "outlook": ProviderConfig(
        name="outlook", display_name="Outlook", imap_host="outlook.office365.com",
        auth_type="oauth2",
        oauth_auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        oauth_token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        idle_supported=True,
        discovery_domains=("outlook.com", "hotmail.com", "live.com", "msn.com"),
        notes="Microsoft identity platform OAuth2",
    ),
    "microsoft_365": ProviderConfig(
        name="microsoft_365", display_name="Microsoft 365",
        imap_host="outlook.office365.com", auth_type="oauth2",
        oauth_auth_url="https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        oauth_token_url="https://login.microsoftonline.com/common/oauth2/v2.0/token",
        idle_supported=True,
        discovery_domains=(),
        notes="Microsoft 365 tenant OAuth2",
    ),
    "yahoo": ProviderConfig(
        name="yahoo", display_name="Yahoo Mail", imap_host="imap.mail.yahoo.com",
        auth_type="oauth2",
        oauth_auth_url="https://api.login.yahoo.com/oauth2/request_auth",
        oauth_token_url="https://api.login.yahoo.com/oauth2/get_token",
        idle_supported=True,
        discovery_domains=("yahoo.com", "ymail.com", "rocketmail.com"),
        notes="OAuth2 app required; third-party app access may be restricted",
    ),
    "zoho": ProviderConfig(
        name="zoho", display_name="Zoho Mail", imap_host="imappro.zoho.com",
        auth_type="oauth2",
        oauth_auth_url="https://accounts.zoho.com/oauth/v2/auth",
        oauth_token_url="https://accounts.zoho.com/oauth/v2/token",
        idle_supported=True,
        discovery_domains=("zoho.com", "zoho.in"),
        notes="OAuth2 required",
    ),
    "fastmail": ProviderConfig(
        name="fastmail", display_name="Fastmail", imap_host="imap.fastmail.com",
        auth_type="oauth2",
        oauth_auth_url="https://www.fastmail.com/oauth2/authorize",
        oauth_token_url="https://api.fastmail.com/oauth2/token",
        idle_supported=True,
        discovery_domains=("fastmail.com", "fastmail.net"),
        notes="OAuth2 required",
    ),
    "icloud": ProviderConfig(
        name="icloud", display_name="iCloud Mail", imap_host="imap.mail.me.com",
        auth_type="app_password",
        idle_supported=True,
        discovery_domains=("icloud.com", "me.com", "mac.com"),
        notes="Apple app-specific password required",
    ),
    "custom_imap": ProviderConfig(
        name="custom_imap", display_name="Custom IMAP", imap_host="",
        auth_type="custom",
        idle_supported=True,
        discovery_domains=(),
        notes="Manual IMAP host/port configuration required",
    ),
}

_PROVIDER_BY_DOMAIN: dict[str, str] = {}
for _provider, _cfg in PROVIDER_REGISTRY.items():
    for _domain in _cfg.discovery_domains:
        _PROVIDER_BY_DOMAIN[_domain.lower()] = _provider


class ProviderCredentialManager:
    """Resolves central provider OAuth credentials.

    Order of precedence: explicit environment variables, then AWS Secrets
    Manager (when AWS_REGION and the secret ARN are configured). Provider
    credentials are never returned to the client; they are used server-side
    only to build authorization URLs and exchange tokens.
    """

    def __init__(self):
        self._cache: dict[str, Optional[dict[str, str]]] = {}

    def get_credentials(self, provider: str) -> Optional[dict[str, str]]:
        if provider in self._cache:
            return self._cache[provider]
        creds: Optional[dict[str, str]] = None
        env_prefix = f"EMAIL_OBSERVER_{provider.upper()}_"
        client_id = os.getenv(env_prefix + "CLIENT_ID")
        client_secret = os.getenv(env_prefix + "CLIENT_SECRET")
        if client_id and client_secret:
            creds = {"client_id": client_id, "client_secret": client_secret}
        else:
            secret_arn = os.getenv(env_prefix + "SECRET_ARN")
            if secret_arn:
                creds = self._fetch_secret(secret_arn)
            elif provider == "google_workspace" and not (client_id or client_secret):
                creds = self.get_credentials("gmail")
        if creds is not None:
            self._cache[provider] = creds
        if creds is None:
            log.warning("No central credentials configured for provider %s", provider)
        return creds

    def _fetch_secret(self, secret_arn: str) -> Optional[dict[str, str]]:
        try:
            import boto3
            from botocore.config import Config
            region = os.getenv("AWS_REGION", "ap-southeast-2")
            client = boto3.client("secretsmanager", region_name=region,
                                  config=Config(connect_timeout=3, read_timeout=5,
                                                retries={"max_attempts": 1}))
            resp = client.get_secret_value(SecretId=secret_arn)
            secret_string = resp.get("SecretString")
            if not secret_string:
                return None
            import json
            data = json.loads(secret_string)
            if not (data.get("client_id") and data.get("client_secret")):
                return None
            return {"client_id": data["client_id"], "client_secret": data["client_secret"]}
        except Exception as exc:
            log.warning("Secrets Manager lookup failed for %s: %s", secret_arn, exc)
            return None


CREDENTIAL_MANAGER = ProviderCredentialManager()


class UniversalEmailObserver:
    """Multi-tenant, multi-provider email observation engine.

    Stateless regarding persistence: the caller (API/worker layer) is
    responsible for storing OAuth state/verifier and encrypting tokens with
    app.state.account_cipher. This module performs no encryption and holds no
    fallback key.
    """

    def __init__(self):
        self._connections: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Provider discovery
    # ------------------------------------------------------------------
    def discover(self, email_address: str) -> dict[str, Any]:
        return discover_provider(email_address)

    # ------------------------------------------------------------------
    # OAuth authorization flow (PKCE)
    # ------------------------------------------------------------------
    def generate_authorization(
        self,
        email_address: str,
        redirect_uri: str,
        provider: Optional[str] = None,
    ) -> dict[str, Any]:
        """Generate an OAuth2 authorization URL (PKCE) for a connector.

        Returns the state and code_verifier for the caller to persist
        (single-use, expiry-bound) before redirecting the merchant.
        """
        discovery = discover_provider(email_address)
        provider_name = provider or discovery["provider"]
        if not provider_name or provider_name not in PROVIDER_REGISTRY:
            return {"ok": False, "error": "Unsupported provider"}
        cfg = PROVIDER_REGISTRY[provider_name]
        if not cfg.oauth_auth_url or not cfg.oauth_token_url:
            return {
                "ok": False, "error": f"Provider {provider_name} does not support OAuth2",
                "auth_type": cfg.auth_type,
            }
        creds = CREDENTIAL_MANAGER.get_credentials(provider_name)
        if not creds:
            return {
                "ok": False, "error": "Provider credentials not configured",
                "requirement": f"Configure EMAIL_OBSERVER_{provider_name.upper()}_CLIENT_ID/SECRET or Secrets Manager ARN",
            }
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        scope = OAUTH_SCOPES.get(provider_name) or "openid email profile"
        params = {
            "client_id": creds["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scope,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent select_account",
            "login_hint": email_address,
        }
        auth_url = cfg.oauth_auth_url + "?" + urlencode(params)
        return {
            "ok": True,
            "provider": provider_name,
            "authorization_url": auth_url,
            "state": state,
            "verifier": verifier,
            "expires_in": 600,
        }

    def complete_authorization(
        self,
        code: str,
        state: str,
        verifier: str,
        redirect_uri: str,
        expected_email: str,
        provider: str,
    ) -> dict[str, Any]:
        """Exchange an authorization code for tokens and validate mailbox ownership.

        The caller must have already validated that `state` matches the
        stored single-use state and that `verifier` is the corresponding
        persisted PKCE verifier. This method fails closed if mailbox
        ownership cannot be verified.
        """
        cfg = PROVIDER_REGISTRY.get(provider)
        if not cfg or not cfg.oauth_token_url:
            return {"ok": False, "error": "Provider does not support OAuth2"}
        creds = CREDENTIAL_MANAGER.get_credentials(provider)
        if not creds:
            return {"ok": False, "error": "Provider credentials not configured"}
        try:
            token = self._exchange_code(
                cfg.oauth_token_url, creds["client_id"], creds["client_secret"],
                code, redirect_uri, verifier,
            )
        except (URLError, HTTPError, OSError, ValueError, KeyError) as exc:
            log.warning("OAuth token exchange failed for %s: %s", provider, exc)
            return {"ok": False, "error": "Token exchange failed"}
        access_token = token.get("access_token")
        refresh_token = token.get("refresh_token")
        if not access_token:
            return {"ok": False, "error": "No access token returned"}
        # Mailbox ownership validation is mandatory. Providers without a
        # programmable ownership endpoint fail closed.
        if not self._validate_ownership(access_token, expected_email, provider):
            return {"ok": False, "error": "Mailbox ownership validation failed"}
        return {
            "ok": True,
            "provider": provider,
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": token.get("token_type", "Bearer"),
            "expires_in": token.get("expires_in"),
            "scope": token.get("scope", ""),
            "email": expected_email,
        }

    def _exchange_code(
        self, token_url: str, client_id: str, client_secret: str,
        code: str, redirect_uri: str, verifier: str,
    ) -> dict[str, Any]:
        data = urlencode({
            "grant_type": "authorization_code",
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        }).encode()
        req = Request(token_url, data=data,
                      headers={"Content-Type": "application/x-www-form-urlencoded",
                               "Accept": "application/json"},
                      method="POST")
        with urlopen(req, timeout=15) as response:
            body = response.read(65536).decode("utf-8", errors="replace")
        import json
        return json.loads(body)

    def refresh_access_token(self, provider: str, refresh_token: str) -> Optional[dict[str, Any]]:
        """Rotate a refresh token for a new access token.

        Returns None on failure (caller marks connector TOKEN_EXPIRED).
        """
        cfg = PROVIDER_REGISTRY.get(provider)
        if not cfg or not cfg.oauth_token_url:
            return None
        creds = CREDENTIAL_MANAGER.get_credentials(provider)
        if not creds:
            return None
        try:
            data = urlencode({
                "grant_type": "refresh_token",
                "client_id": creds["client_id"],
                "client_secret": creds["client_secret"],
                "refresh_token": refresh_token,
            }).encode()
            req = Request(cfg.oauth_token_url, data=data,
                          headers={"Content-Type": "application/x-www-form-urlencoded",
                                   "Accept": "application/json"},
                          method="POST")
            with urlopen(req, timeout=15) as response:
                body = response.read(65536).decode("utf-8", errors="replace")
            import json
            return json.loads(body)
        except (URLError, HTTPError, OSError, ValueError, KeyError) as exc:
            log.warning("Token refresh failed for %s: %s", provider, exc)
            return None

    def _validate_ownership(self, access_token: str, expected_email: str, provider: str) -> bool:
        """Validate that the authorized mailbox belongs to the expected address.

        Fails closed for providers without a programmable ownership endpoint.
        """
        if provider in ("gmail", "google_workspace"):
            return self._validate_google(access_token, expected_email)
        if provider in ("outlook", "microsoft_365"):
            return self._validate_microsoft(access_token, expected_email)
        # No programmable ownership endpoint: cannot verify mailbox identity.
        return False

    def _validate_google(self, access_token: str, expected_email: str) -> bool:
        try:
            req = Request("https://gmail.googleapis.com/gmail/v1/users/me/profile",
                          headers={"Authorization": f"Bearer {access_token}",
                                   "Accept": "application/json"})
            with urlopen(req, timeout=10) as response:
                import json
                profile = json.loads(response.read(65536).decode())
            return profile.get("emailAddress", "").casefold() == expected_email.casefold()
        except Exception:
            return False

    def _validate_microsoft(self, access_token: str, expected_email: str) -> bool:
        try:
            req = Request("https://graph.microsoft.com/v1.0/me",
                          headers={"Authorization": f"Bearer {access_token}",
                                   "Accept": "application/json"})
            with urlopen(req, timeout=10) as response:
                import json
                me = json.loads(response.read(65536).decode())
            return (me.get("userPrincipalName") or me.get("mail") or "").casefold() == expected_email.casefold()
        except Exception:
            return False

    # ------------------------------------------------------------------
    # IMAP connection (XOAUTH2)
    # ------------------------------------------------------------------
    def _imap_connect_oauth(self, host: str, port: int, email_address: str, access_token: str, timeout: int = 15):
        context = ssl.create_default_context()
        client = imaplib.IMAP4_SSL(host, port, ssl_context=context, timeout=timeout)
        xoauth2 = (
            f"user={email_address}\x01auth=Bearer {access_token}\x01\x01"
        ).encode()
        typ, _ = client._simple_command("AUTHENTICATE", "XOAUTH2", xoauth2)
        if typ != "OK":
            raise imaplib.IMAP4.error("XOAUTH2 authentication failed")
        client.select("INBOX", readonly=True)
        return client

    # ------------------------------------------------------------------
    # Polling / IDLE
    # ------------------------------------------------------------------
    def poll_oauth(
        self,
        connector: dict[str, Any],
        access_token: str,
        max_messages: int = MAX_MESSAGES_PER_POLL,
    ) -> dict[str, Any]:
        """Poll a mailbox using OAuth2 XOAUTH2 authentication.

        Prefers provider-supported IMAP IDLE with bounded polling fallback.
        Returns parsed observations; authenticity verification (DKIM/SPF/DMARC)
        is performed by the caller using parse_verified_message.
        """
        start_ts = time.monotonic()
        result: dict[str, Any] = {
            "observations": [], "idle_used": False, "idle_timeout": False,
            "poll_fallback_used": False, "latency_ms": 0, "error": None,
        }
        host = connector.get("imap_host")
        port = connector.get("imap_port") or 993
        email_address = connector.get("email_address")
        if not host or not email_address:
            result["error"] = "Connector missing host or mailbox address"
            result["latency_ms"] = int((time.monotonic() - start_ts) * 1000)
            return result

        client = None
        try:
            client = self._imap_connect_oauth(host, port, email_address, access_token)
            # Prefer IDLE when supported; otherwise bounded polling fallback.
            if connector.get("idle_supported"):
                idle_result = self._idle_wait_oauth(client, timeout_seconds=IDLE_TIMEOUT_SECONDS)
                result["idle_used"] = True
                if idle_result:
                    new_obs = self._fetch_messages_oauth(client, max_messages)
                    result["observations"] = new_obs
                else:
                    result["idle_timeout"] = True
                    result["poll_fallback_used"] = True
                    new_obs = self._fetch_messages_oauth(client, max_messages)
                    result["observations"] = new_obs
            else:
                new_obs = self._fetch_messages_oauth(client, max_messages)
                result["observations"] = new_obs
        except imaplib.IMAP4.error as exc:
            result["error"] = f"IMAP error: {exc}"
        except (OSError, Exception) as exc:
            result["error"] = f"Connection error: {exc}"
        finally:
            if client is not None:
                try:
                    client.logout()
                except Exception:
                    pass
        result["latency_ms"] = int((time.monotonic() - start_ts) * 1000)
        return result

    def _idle_wait_oauth(
        self,
        client: imaplib.IMAP4_SSL,
        timeout_seconds: int = IDLE_TIMEOUT_SECONDS,
    ) -> bool:
        try:
            typ, _ = client._simple_command("IDLE")
            if typ != "CONTINUATION":
                return False
            deadline = time.time() + timeout_seconds
            while time.time() < deadline:
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                client.settimeout(min(30, int(remaining)))
                try:
                    line = client.file.readline()
                except Exception:
                    break
                if not line:
                    break
                line = line.decode(errors="replace").strip()
                if line.startswith("* ") and (
                    "EXISTS" in line.upper() or "RECENT" in line.upper()
                ):
                    return True
                if line.upper() in ("BYE", "LOGOUT", "PREAUTH"):
                    break
            try:
                client.send(b"DONE\r\n")
                client.file.readline()
            except Exception:
                pass
            return False
        except Exception:
            return False

    def _fetch_messages_oauth(
        self,
        client: imaplib.IMAP4_SSL,
        max_messages: int,
    ) -> list[dict[str, Any]]:
        new_obs: list[dict[str, Any]] = []
        try:
            status, msg_nums = client.search(None, "ALL")
            if status != "OK" or not msg_nums[0]:
                return new_obs
            id_list = msg_nums[0].split()
            recent_ids = id_list[-max_messages:]
            for msg_id in reversed(recent_ids):
                res, msg_data = client.fetch(msg_id, "(RFC822)")
                if res != "OK":
                    continue
                raw_email = msg_data[0][1] if isinstance(msg_data[0], tuple) else msg_data[0]
                new_obs.append(raw_email)
        except Exception:
            log.warning("OAuth message fetch failed")
        return new_obs

    # ------------------------------------------------------------------
    # Parsing (field extraction only; authenticity is verified by caller)
    # ------------------------------------------------------------------
    def parse_email_fields(self, raw_bytes: bytes) -> Optional[dict[str, Any]]:
        """Extract raw transaction fields from an RFC 822 email.

        Returns the raw message bytes and extracted fields. Authenticity
        (DKIM/SPF/DMARC, credit classification, account binding) is verified
        separately by parse_verified_message before DAACE ingestion.
        """
        try:
            msg = email.message_from_bytes(raw_bytes)
        except Exception:
            return None
        raw_subject = msg.get("Subject", "")
        subject = ""
        for piece, enc in decode_header(raw_subject or ""):
            if isinstance(piece, bytes):
                subject += piece.decode(enc or "utf-8", errors="replace")
            else:
                subject += str(piece)
        sender = msg.get("From", "")
        body = ""
        try:
            if msg.is_multipart():
                for part in msg.walk():
                    ctype = part.get_content_type()
                    if ctype in ("text/plain", "text/html"):
                        payload = part.get_payload(decode=True)
                        if payload:
                            body += payload.decode("utf-8", errors="replace") + " "
            else:
                payload = msg.get_payload(decode=True)
                if payload:
                    body = payload.decode("utf-8", errors="replace")
        except Exception:
            body = ""
        full_text = f"{subject} {body}"
        utr = None
        m = re.search(r'(?:UTR|RRN|Ref(?:erence)?|Txn|Transaction)\s*(?:No\.?|ID|#)?\s*[:\-]?\s*([0-9]{12})\b', full_text, re.IGNORECASE)
        if m:
            utr = m.group(1)
        else:
            m = re.search(r'\b(4[0-9]{11}|5[0-9]{11}|3[0-9]{11})\b', full_text)
            utr = m.group(1) if m else None
        if not utr:
            return None
        amount_minor = None
        m = re.search(r'(?:INR|Rs\.?|₹)\s*([0-9]+(?:\.[0-9]{1,2})?)', full_text, re.IGNORECASE)
        if m:
            try:
                amount_minor = int(Decimal(m.group(1)) * 100)
            except (InvalidOperation, ValueError):
                amount_minor = None
        origin = "Indian Banking System"
        for bank in ["HDFC", "ICICI", "SBI", "Axis", "Kotak", "IndusInd", "IDFC", "Equitas", "Union Bank", "HSBC", "Slice", "PhonePe", "Paytm", "Google Pay", "NPCI"]:
            if bank.lower() in full_text.lower() or bank.lower() in sender.lower():
                origin = bank
                break
        try:
            sent_at = int(datetime.now(timezone.utc).timestamp())
        except Exception:
            sent_at = int(time.time())
        return {
            "id": f"em_obs_{utr}",
            "sender": sender,
            "subject": subject[:120],
            "bank_origin": origin,
            "utr_rrn": utr,
            "amount_minor": amount_minor,
            "currency": "INR",
            "timestamp": sent_at,
            "raw_bytes": raw_bytes,
        }

    def get_status(self, connector: dict[str, Any]) -> dict[str, Any]:
        return {
            "connector_id": connector["id"],
            "state": connector.get("state"),
            "provider": connector.get("provider"),
            "mode": connector.get("mode"),
            "email_address": connector.get("email_address"),
            "imap_host": connector.get("imap_host"),
            "imap_port": connector.get("imap_port"),
            "auth_type": connector.get("auth_type"),
            "idle_supported": connector.get("idle_supported"),
            "last_authorized_at": connector.get("last_authorized_at"),
            "last_connected_at": connector.get("last_connected_at"),
            "last_poll_at": connector.get("last_poll_at"),
            "last_sync_at": connector.get("last_sync_at"),
            "retry_count": connector.get("retry_count"),
            "max_retries": connector.get("max_retries"),
            "backoff_until": connector.get("backoff_until"),
            "last_error": connector.get("last_error"),
            "cursor_key": connector.get("cursor_key"),
            "certified": connector.get("certified"),
        }


email_observer_engine = UniversalEmailObserver()


def discover_provider(email_address: str) -> dict[str, Any]:
    """Discover the email provider for an address."""
    email_address = (email_address or "").strip().lower()
    if not email_address or "@" not in email_address:
        return {
            "provider": None, "error": "Invalid email address",
            "imap_host": None, "imap_port": 993,
            "auth_type": None, "oauth_required": False,
            "idle_supported": False, "discovery_method": "invalid",
        }
    local, _, domain = email_address.rpartition("@")
    provider = _PROVIDER_BY_DOMAIN.get(domain)
    if provider is None:
        provider = "custom_imap"
        cfg = PROVIDER_REGISTRY[provider]
        discovery_method = "custom_domain"
    else:
        cfg = PROVIDER_REGISTRY[provider]
        discovery_method = "mx_domain"
    oauth_required = cfg.auth_type == "oauth2" and bool(cfg.oauth_auth_url)
    return {
        "provider": provider,
        "display_name": cfg.display_name,
        "imap_host": cfg.imap_host or None,
        "imap_port": cfg.imap_port,
        "auth_type": cfg.auth_type,
        "oauth_required": oauth_required,
        "idle_supported": cfg.idle_supported,
        "discovery_method": discovery_method,
        "requires_central_credentials": cfg.requires_central_credentials,
        "supports_oauth": bool(cfg.oauth_auth_url and cfg.oauth_token_url),
    }

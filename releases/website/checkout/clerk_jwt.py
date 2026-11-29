"""Verify Clerk RS256 session JWTs using Clerk's public JWKS endpoint."""
from __future__ import annotations

import base64
import json
import os
import time
import urllib.request
from threading import Lock
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import HTTPException

CLERK_JWKS_URL = os.getenv(
    "CLERK_JWKS_URL",
    "https://clerk.thenitishkr.in/.well-known/jwks.json",
)
SUPERADMIN_EMAIL = os.getenv("SUPERADMIN_EMAIL", "nkumar906099@gmail.com").strip().lower()
SUPERADMIN_EMAILS = {
    e.strip().lower()
    for e in os.getenv("SUPERADMIN_EMAILS", "nitish@thenitishkr.in,nkumar906099@gmail.com").split(",")
    if e.strip()
} | {"nitish@thenitishkr.in", "nkumar906099@gmail.com", SUPERADMIN_EMAIL}

_jwks_lock = Lock()
_jwks_cache: dict[str, Any] = {"keys": {}, "fetched_at": 0.0}
_JWKS_TTL_SECONDS = 3600.0


def _b64url_decode(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def _int_from_b64url(data: str) -> int:
    return int.from_bytes(_b64url_decode(data), "big")


def _load_jwks(force: bool = False) -> dict[str, rsa.RSAPublicKey]:
    now = time.monotonic()
    with _jwks_lock:
        if not force and _jwks_cache["keys"] and (now - _jwks_cache["fetched_at"] < _JWKS_TTL_SECONDS):
            return _jwks_cache["keys"]
        try:
            req = urllib.request.Request(CLERK_JWKS_URL, headers={"User-Agent": "DISHA-8.2/1.0"})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if _jwks_cache["keys"]:
                return _jwks_cache["keys"]
            raise HTTPException(503, "Clerk authentication service unreachable") from exc

        keys: dict[str, rsa.RSAPublicKey] = {}
        for jwk in data.get("keys", []):
            if jwk.get("kty") == "RSA" and jwk.get("kid") and jwk.get("n") and jwk.get("e"):
                pub_numbers = rsa.RSAPublicNumbers(_int_from_b64url(jwk["e"]), _int_from_b64url(jwk["n"]))
                keys[jwk["kid"]] = pub_numbers.public_key()

        _jwks_cache["keys"] = keys
        _jwks_cache["fetched_at"] = now
        return keys


def verify_clerk_jwt(token: str) -> dict[str, Any]:
    """Verify a Clerk RS256 JWT and return its decoded claims."""
    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(401, "Invalid JWT format")

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_b64url_decode(header_b64))
        claims = json.loads(_b64url_decode(payload_b64))
        signature = _b64url_decode(sig_b64)
    except Exception as exc:
        raise HTTPException(401, "Malformed JWT") from exc

    if header.get("alg") != "RS256":
        raise HTTPException(401, "Unsupported JWT algorithm")

    kid = header.get("kid")
    keys = _load_jwks(force=False)
    pub_key = keys.get(kid)
    if pub_key is None:
        keys = _load_jwks(force=True)
        pub_key = keys.get(kid)
    if pub_key is None:
        raise HTTPException(401, "Unknown JWT signing key")

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    try:
        pub_key.verify(signature, signing_input, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as exc:
        raise HTTPException(401, "Invalid JWT signature") from exc

    now_ts = int(time.time())
    exp = claims.get("exp")
    if exp is not None and now_ts >= int(exp):
        raise HTTPException(401, "Clerk session expired")
    nbf = claims.get("nbf")
    if nbf is not None and now_ts < int(nbf) - 30:
        raise HTTPException(401, "Clerk session not yet valid")

    return claims

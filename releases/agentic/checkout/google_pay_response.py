"""Google Pay India Web response authentication, diagnostic only.
Official algorithm: ECDSA/SHA256 over lowercase SHA256 hex of raw tezResponse.
Keys from https://developers.google.com/static/pay/india/api/web/google_pay_public_keys.json
(snapshot checked 2026-12-07). Unknown key IDs fail closed; review rotation before release.
"""
import base64
import hashlib
import json
import re
from decimal import Decimal
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

PUBLIC_KEYS = {
    "PAYMENT_RESPONSE_V1": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEMA6dvlhvgEiyQ+VNDfvfvA5iRpu1VO5+m8NTzwAuUWV6FZK/lGNN0q9T+n16CzwE89hK5gc5xbXVrxn2urfo0A==",
    "PAYMENT_RESPONSE_V2": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE0Zq3LQ4ryaHR7QVujSvEiVWD7WDCHKhdKOB6t4Tj1eFGE8TjYqFRx7CeHn5JrIUEESi7wnvvztipeBx4nEujWA==",
}


def _unique_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Duplicate JSON key")
        result[k] = v
    return result


def verify_response(raw, signature, key_id, *, vpa, amount_paise, reference):
    """Authenticate provider message and check server-side order binding.
    Never changes financial state, emits a financial callback, or invents an RRN.
    """
    result = {"signature_verified": False, "order_bound": False,
              "financially_verified": False, "rrn": None, "provider_status": None,
              "transaction_id": None, "reason": "INVALID_SIGNATURE"}
    if key_id not in PUBLIC_KEYS:
        return dict(result, reason="UNKNOWN_KEY_ID")
    if not isinstance(raw, str) or not 1 <= len(raw) <= 8192:
        return dict(result, reason="INVALID_PAYLOAD")
    if not isinstance(signature, str) or not re.fullmatch(r"[0-9a-f]{2,160}", signature) or len(signature) % 2:
        return result
    try:
        key = serialization.load_der_public_key(base64.b64decode(PUBLIC_KEYS[key_id], validate=True))
        key.verify(bytes.fromhex(signature), hashlib.sha256(raw.encode("utf-8")).hexdigest().encode("ascii"),
                   ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError, TypeError):
        return result
    result["signature_verified"] = True
    try:
        data = json.loads(raw, object_pairs_hook=_unique_object)
        if not isinstance(data, dict):
            raise ValueError("Not an object")
        amount = data.get("amount")
        status = data.get("Status")
        txn = data.get("txnId")
        if not isinstance(amount, str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", amount):
            raise ValueError("Invalid amount")
        if not isinstance(status, str) or status not in {"SUCCESS", "FAILURE", "SUBMITTED"}:
            raise ValueError("Invalid status")
        if not isinstance(txn, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", txn):
            raise ValueError("Invalid transaction ID")
        if data.get("toVpa") != vpa or data.get("txnRef") != reference or Decimal(amount) * 100 != amount_paise:
            return dict(result, reason="ORDER_MISMATCH")
        return dict(result, order_bound=True, provider_status=status, transaction_id=txn,
                    reason="SIGNED_RESPONSE_RECEIVED")
    except (ValueError, TypeError):
        return dict(result, reason="INVALID_SIGNED_PAYLOAD")

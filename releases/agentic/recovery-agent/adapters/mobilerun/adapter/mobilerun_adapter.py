"""Mobilerun Adapter - Authorized Android Observation Interface.

Provides executable integration with Mobilerun for authorized mobile
observation. Discovers registered receiver-side Android devices, confirms
connectivity, verifies observer enrollment and permissions, retrieves
authorized payment notifications, and extracts structured transaction
observations.

Upstream: https://github.com/droidrun/mobilerun.git
Pinned SHA: e34004270a9d7b68824b94a3a5ba6698cefea69d

No upstream source code is executed - this is a pure adapter layer that
communicates with the Mobilerun API over HTTP. Observation alone does NOT
set financially_verified.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class MobilerunDevice:
    """Mobilerun Android device record."""
    device_id: str
    device_name: Optional[str] = None
    android_version: Optional[str] = None
    sdk_level: Optional[int] = None
    enrolled: bool = False
    observer_permission_granted: bool = False
    connected: bool = False
    last_heartbeat: Optional[int] = None
    public_key_pem: Optional[str] = None
    monitored_packages: List[str] = field(default_factory=list)


@dataclass
class MobilerunObservation:
    """Mobilerun payment observation record."""
    observation_id: str
    device_id: str
    order_id: Optional[str]
    amount_paise: Optional[int]
    currency: str
    transaction_reference: Optional[str]
    observation_timestamp: int
    evidence_provenance: str
    raw_payload: dict
    signature: Optional[str] = None


class MobilerunAdapter:
    """Adapter for Mobilerun Android observation.

    Discovers registered receiver-side Android devices, confirms actual
    device connectivity, verifies observer enrollment and permissions,
    retrieves authorized payment notifications, extracts structured
    transaction observations, and cryptographically authenticates
    observation submissions.
    """

    ALLOWLISTED_PACKAGES = (
        "com.google.android.apps.nbu.paisa.user",  # Google Pay
        "com.phonepe.app",                          # PhonePe
        "net.one97.paytm",                          # Paytm UPI
        "in.org.npci.upiapp",                       # BHIM
    )

    def __init__(self, api_base_url: str = "", api_key: str = "", webhook_secret: str = ""):
        self.api_base_url = api_base_url.rstrip("/") if api_base_url else ""
        self.api_key = api_key
        self.webhook_secret = webhook_secret
        self.upstream_cloned = False
        self._timeout_seconds = 10
        self._max_retries = 3
        self._seen_dedupe_keys: set = set()

    def _headers(self) -> dict:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _get(self, path: str) -> dict:
        if not self.api_base_url:
            raise ConnectionError("Mobilerun API base URL not configured")
        url = self.api_base_url + path
        last_error: Optional[Exception] = None
        for attempt in range(self._max_retries):
            try:
                req = urllib.request.Request(url, headers=self._headers(), method="GET")
                with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                    body = resp.read()
                    if not body:
                        return {}
                    return json.loads(body.decode("utf-8"))
            except (urllib.error.URLError, urllib.error.HTTPError, OSError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt == self._max_retries - 1:
                    break
        raise ConnectionError(f"Mobilerun API request failed: {last_error}")

    def _post(self, path: str, payload: dict) -> dict:
        if not self.api_base_url:
            raise ConnectionError("Mobilerun API base URL not configured")
        url = self.api_base_url + path
        body = json.dumps(payload).encode("utf-8")
        headers = self._headers()
        headers["Content-Length"] = str(len(body))
        last_error: Optional[Exception] = None
        for attempt in range(self._max_retries):
            try:
                req = urllib.request.Request(url, data=body, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self._timeout_seconds) as resp:
                    resp_body = resp.read()
                    if not resp_body:
                        return {}
                    return json.loads(resp_body.decode("utf-8"))
            except (urllib.error.URLError, urllib.error.HTTPError, OSError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt == self._max_retries - 1:
                    break
        raise ConnectionError(f"Mobilerun API request failed: {last_error}")

    def status(self) -> dict:
        """Report honest upstream availability."""
        configured = bool(self.api_base_url and self.api_key)
        reachable = False
        error_message: Optional[str] = None
        if configured:
            try:
                self._get("/health")
                reachable = True
            except Exception as exc:  # noqa: BLE001
                error_message = str(exc)
        return {
            "framework": "mobilerun",
            "upstream_cloned": self.upstream_cloned,
            "configured": configured,
            "reachable": reachable,
            "mode": "http_adapter",
            "error_message": error_message,
            "observation_testing_only": True,
        }

    def discover_devices(self) -> List[MobilerunDevice]:
        """Discover registered receiver-side Android devices."""
        if not self.api_base_url:
            return []
        data = self._get("/api/v1/devices")
        devices: List[MobilerunDevice] = []
        for item in data if isinstance(data, list) else data.get("devices", []):
            devices.append(MobilerunDevice(
                device_id=str(item.get("device_id", "")),
                device_name=item.get("device_name"),
                android_version=item.get("android_version"),
                sdk_level=item.get("sdk_level"),
                enrolled=bool(item.get("enrolled", False)),
                observer_permission_granted=bool(item.get("observer_permission_granted", False)),
                connected=bool(item.get("connected", False)),
                last_heartbeat=item.get("last_heartbeat"),
                public_key_pem=item.get("public_key_pem"),
                monitored_packages=list(item.get("monitored_packages", [])),
            ))
        return devices

    def confirm_connectivity(self, device_id: str) -> dict:
        """Confirm actual device connectivity for a device."""
        if not self.api_base_url:
            return {"device_id": device_id, "connected": False, "error": "API not configured"}
        data = self._post(f"/api/v1/devices/{device_id}/connectivity", {"check": True})
        return {
            "device_id": device_id,
            "connected": bool(data.get("connected", False)),
            "last_seen": data.get("last_seen"),
            "adb_available": bool(data.get("adb_available", False)),
        }

    def verify_observer_enrollment(self, device_id: str) -> dict:
        """Verify observer enrollment and permissions for a device."""
        if not self.api_base_url:
            return {"device_id": device_id, "enrolled": False, "error": "API not configured"}
        data = self._get(f"/api/v1/devices/{device_id}/observer")
        return {
            "device_id": device_id,
            "enrolled": bool(data.get("enrolled", False)),
            "permission_granted": bool(data.get("permission_granted", False)),
            "package": data.get("package"),
            "listener_active": bool(data.get("listener_active", False)),
        }

    def retrieve_payment_notifications(
        self,
        device_id: str,
        since: Optional[int] = None,
    ) -> List[MobilerunObservation]:
        """Retrieve authorized payment notifications from a device."""
        if not self.api_base_url:
            return []
        params = ""
        if since is not None:
            params = f"?since={since}"
        data = self._get(f"/api/v1/devices/{device_id}/notifications{params}")
        observations: List[MobilerunObservation] = []
        for item in data if isinstance(data, list) else data.get("notifications", []):
            # Only process payment notifications from allowlisted packages
            package = str(item.get("package", ""))
            if package not in self.ALLOWLISTED_PACKAGES:
                continue
            # Exclude OTPs, unrelated messages, non-payment content
            if not self._is_payment_notification(item):
                continue
            obs_id = item.get("observation_id") or hashlib.sha256(
                f"{device_id}:{item.get('timestamp', 0)}:{item.get('reference', '')}".encode()
            ).hexdigest()[:32]
            # Deduplicate
            dedupe_key = f"{device_id}:{item.get('reference', '')}:{item.get('timestamp', 0)}"
            if dedupe_key in self._seen_dedupe_keys:
                continue
            self._seen_dedupe_keys.add(dedupe_key)
            observations.append(MobilerunObservation(
                observation_id=obs_id,
                device_id=device_id,
                order_id=item.get("order_id"),
                amount_paise=item.get("amount_paise"),
                currency=str(item.get("currency", "INR")),
                transaction_reference=item.get("transaction_reference") or item.get("rrn"),
                observation_timestamp=int(item.get("timestamp", time.time())),
                evidence_provenance=str(item.get("provenance", "device_observed")),
                raw_payload=dict(item),
                signature=item.get("signature"),
            ))
        return observations

    def _is_payment_notification(self, item: dict) -> bool:
        """Check if a notification is a payment notification (not OTP, etc.)."""
        text = " ".join(str(item.get(k, "")) for k in ("title", "body", "text", "content"))
        text_lower = text.lower()
        payment_indicators = ("credited", "received", "paid", "rup", "₹", "inr", "upi", "transaction")
        exclusion_indicators = ("otp", "one-time", "verification code", "pin", "login", "password")
        if any(exc in text_lower for exc in exclusion_indicators):
            return False
        return any(ind in text_lower for ind in payment_indicators)

    def verify_observation_signature(
        self,
        observation: MobilerunObservation,
        device_public_key_pem: str,
    ) -> bool:
        """Cryptographically authenticate an observation submission."""
        if not observation.signature or not self.webhook_secret:
            return False
        try:
            payload_canonical = json.dumps(observation.raw_payload, sort_keys=True).encode("utf-8")
            expected = hmac.new(
                self.webhook_secret.encode("utf-8"),
                payload_canonical,
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(observation.signature, expected)
        except Exception:
            return False

    def record_heartbeat(self, device_id: str, timestamp: Optional[int] = None) -> dict:
        """Report genuine device heartbeat and availability."""
        ts = timestamp or int(time.time())
        if not self.api_base_url:
            return {"device_id": device_id, "heartbeat_recorded": False, "error": "API not configured"}
        data = self._post(f"/api/v1/devices/{device_id}/heartbeat", {"timestamp": ts})
        return {
            "device_id": device_id,
            "heartbeat_recorded": True,
            "timestamp": ts,
            "acknowledged": bool(data.get("acknowledged", False)),
        }

    def execute_task(self, task_type: str, task_payload: dict) -> dict:
        """Execute a typed task against the Mobilerun upstream.

        Returns a standardized result dict:
          {"status": "PENDING|RUNNING|COMPLETED|FAILED|DEAD_LETTERED",
           "result": {...}, "error_message": "..."}

        Observation alone does NOT set financially_verified. All results
        are candidate observations subject to DAACE validation.
        """
        try:
            if task_type == "discover_devices":
                devices = self.discover_devices()
                return {
                    "status": "COMPLETED",
                    "result": {
                        "devices": [
                            {
                                "device_id": d.device_id,
                                "device_name": d.device_name,
                                "android_version": d.android_version,
                                "sdk_level": d.sdk_level,
                                "enrolled": d.enrolled,
                                "observer_permission_granted": d.observer_permission_granted,
                                "connected": d.connected,
                                "last_heartbeat": d.last_heartbeat,
                                "public_key_pem": d.public_key_pem,
                                "monitored_packages": d.monitored_packages,
                            }
                            for d in devices
                        ]
                    },
                    "error_message": None,
                }
            elif task_type == "confirm_connectivity":
                device_id = str(task_payload.get("device_id", ""))
                return {
                    "status": "COMPLETED",
                    "result": self.confirm_connectivity(device_id),
                    "error_message": None,
                }
            elif task_type == "verify_observer_enrollment":
                device_id = str(task_payload.get("device_id", ""))
                return {
                    "status": "COMPLETED",
                    "result": self.verify_observer_enrollment(device_id),
                    "error_message": None,
                }
            elif task_type == "retrieve_payment_notifications":
                device_id = str(task_payload.get("device_id", ""))
                since = task_payload.get("since")
                observations = self.retrieve_payment_notifications(device_id, since)
                return {
                    "status": "COMPLETED",
                    "result": {
                        "observations": [
                            {
                                "observation_id": o.observation_id,
                                "device_id": o.device_id,
                                "order_id": o.order_id,
                                "amount_paise": o.amount_paise,
                                "currency": o.currency,
                                "transaction_reference": o.transaction_reference,
                                "observation_timestamp": o.observation_timestamp,
                                "evidence_provenance": o.evidence_provenance,
                                "signature": o.signature,
                            }
                            for o in observations
                        ]
                    },
                    "error_message": None,
                }
            elif task_type == "verify_observation_signature":
                observation = task_payload.get("observation", {})
                device_public_key_pem = str(task_payload.get("device_public_key_pem", ""))
                obs = MobilerunObservation(
                    observation_id=str(observation.get("observation_id", "")),
                    device_id=str(observation.get("device_id", "")),
                    order_id=observation.get("order_id"),
                    amount_paise=observation.get("amount_paise"),
                    currency=str(observation.get("currency", "INR")),
                    transaction_reference=observation.get("transaction_reference"),
                    observation_timestamp=int(observation.get("observation_timestamp", 0)),
                    evidence_provenance=str(observation.get("evidence_provenance", "")),
                    raw_payload=observation.get("raw_payload", {}),
                    signature=observation.get("signature"),
                )
                valid = self.verify_observation_signature(obs, device_public_key_pem)
                return {
                    "status": "COMPLETED",
                    "result": {"valid": valid},
                    "error_message": None,
                }
            elif task_type == "record_heartbeat":
                device_id = str(task_payload.get("device_id", ""))
                timestamp = task_payload.get("timestamp")
                return {
                    "status": "COMPLETED",
                    "result": self.record_heartbeat(device_id, timestamp),
                    "error_message": None,
                }
            else:
                return {
                    "status": "FAILED",
                    "result": None,
                    "error_message": f"Unknown task type: {task_type}",
                }
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "FAILED",
                "result": None,
                "error_message": str(exc),
            }

"""Explicitly bound, private Android workspace runtime. Never invents device state.

A deployment operator must bind each registered device to a separately
provisioned authenticated ADB endpoint and expected Android serial.
No request can select a host, serial, or EC2 instance ID.
"""
from __future__ import annotations

import ipaddress
import json
import os
import shutil
import subprocess

class RuntimeUnavailable(RuntimeError):
    pass


class WorkspaceRuntime:
    def __init__(self, merchant_id, device_id, binding):
        self.merchant_id = merchant_id
        self.device_id = device_id
        self.host = binding["host"]
        self.port = binding["port"]
        self.serial = binding["serial"]
        self.adb = shutil.which("adb")

    @classmethod
    def for_device(cls, merchant_id, device_id):
        try:
            bindings = json.loads(os.environ.get("ANDROID_WORKSPACE_BINDINGS", "{}"))
            binding = bindings[device_id]
            if binding.get("purpose") != "isolated-development":
                raise ValueError("isolated development binding required")
            address = ipaddress.IPv4Address(binding["host"])
            if not any(address in ipaddress.IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
                raise ValueError("private endpoint required")
            if binding["merchant_id"] != merchant_id or not binding["serial"] or not 1 <= binding["port"] <= 65535:
                raise ValueError("invalid binding")
            if any(other_id != device_id and isinstance(other, dict) and (other.get("host"), other.get("port")) == (binding["host"], binding["port"]) for other_id, other in bindings.items()):
                raise ValueError("shared endpoint")
            return cls(merchant_id, device_id, binding)
        except (KeyError, ValueError, TypeError, AttributeError):
            raise RuntimeUnavailable("Dedicated Android runtime is not configured for this device.") from None

    @property
    def endpoint(self):
        return f"{self.host}:{self.port}"

    def _run(self, args, timeout=5):
        if not self.adb:
            raise RuntimeUnavailable("Android transport unavailable.")
        try:
            proc = subprocess.run([self.adb, "-s", self.endpoint, *args],
                                  capture_output=True, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeUnavailable("Android transport unavailable.") from None
        if proc.returncode != 0:
            raise RuntimeUnavailable("Android operation did not complete.")
        return proc.stdout

    def probe(self):
        if not self.adb:
            return False
        try:
            subprocess.run([self.adb, "connect", self.endpoint], capture_output=True, timeout=3, check=False)
            if self._run(["get-state"]).strip() != b"device":
                return False
            if self._run(["shell", "getprop", "ro.serialno"]).decode("utf-8", "strict").strip() != self.serial:
                return False
            return self._run(["shell", "getprop", "sys.boot_completed"]).strip() == b"1"
        except (OSError, subprocess.TimeoutExpired, RuntimeUnavailable, UnicodeError):
            return False

    def _require_online(self):
        if not self.probe():
            raise RuntimeUnavailable("Assigned Android runtime is offline or its identity is unverified.")

    def screenshot(self):
        self._require_online()
        image = self._run(["exec-out", "screencap", "-p"])
        if not image.startswith(b"\x89PNG\r\n\x1a\n") or len(image) < 24:
            raise RuntimeUnavailable("No fresh Android screen was captured.")
        return image

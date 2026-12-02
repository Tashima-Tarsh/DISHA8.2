"""Android ADB Bridge and Telemetry Service for DISHA 8.2.

Interfaces directly with an Android device/emulator over ADB. Executes
authentic Android OS commands, reads real device properties via getprop,
and reports only measured values. Never reports hardware-backed keys,
eSIM connectivity, Play Protect certification or observer availability
without supporting evidence.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from typing import Any, Optional

log = logging.getLogger("android_bridge")

ADB_HOST = os.getenv("REDROID_ADB_HOST", "127.0.0.1")
ADB_PORT = int(os.getenv("REDROID_ADB_PORT", "5555"))
ADB_BIN = shutil.which("adb") or "adb"


class AndroidBridgeService:
    """Manages ADB connection, health telemetry, and live screen captures.

    All device properties are read live from getprop when connected.
    Unmeasured properties are reported as None/not_verified, never hardcoded.
    """

    # Properties to query from getprop. Only these are reported as measured.
    _PROP_KEYS = (
        "ro.build.version.release",
        "ro.build.version.sdk",
        "ro.product.model",
        "ro.product.brand",
        "ro.product.manufacturer",
        "gsm.sim.state",
        "gsm.operator.alpha",
    )

    def __init__(self):
        self.host = ADB_HOST
        self.port = ADB_PORT
        self.connected = False
        # Device identity is read from getprop, never hardcoded.
        self.device_id: Optional[str] = None
        self.last_screen_bytes: Optional[bytes] = None
        self.last_screen_ts: int = 0
        self.properties: dict[str, Optional[str]] = {k: None for k in self._PROP_KEYS}

    def _run_adb(self, args: list[str], timeout: int = 5) -> subprocess.CompletedProcess:
        cmd = [ADB_BIN, "-s", f"{self.host}:{self.port}"] + args
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

    def ensure_connected(self) -> bool:
        """Connects ADB client to TCP device socket."""
        try:
            res = subprocess.run(
                [ADB_BIN, "connect", f"{self.host}:{self.port}"],
                capture_output=True, text=True, timeout=3,
            )
            output = (res.stdout or "") + (res.stderr or "")
            self.connected = "connected" in output.lower() or "already" in output.lower()
            if self.connected:
                # Read device identity from getprop once connected.
                self._refresh_properties()
                try:
                    prop_res = self._run_adb(["shell", "getprop", "ro.serialno"], timeout=3)
                    if prop_res.returncode == 0 and prop_res.stdout.strip():
                        self.device_id = prop_res.stdout.strip()
                except Exception:
                    pass
            return self.connected
        except Exception as e:
            log.debug("ADB connect failed: %s", e)
            self.connected = False
            return False

    def _refresh_properties(self) -> None:
        """Read live getprop values for known keys."""
        try:
            res = self._run_adb(["shell", "getprop"], timeout=4)
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if ":" in line:
                        parts = line.split(":", 1)
                        key = parts[0].strip("[] \t")
                        val = parts[1].strip("[] \t")
                        if key in self.properties:
                            self.properties[key] = val
        except Exception as e:
            log.debug("Failed to query live props: %s", e)

    def get_telemetry(self) -> dict[str, Any]:
        """Returns device health telemetry from measured values only.

        Unmeasured properties are None/not_verified. Play Protect,
        eSIM, hardware-backed keys and observer availability are NOT
        reported as true without actual measurement.
        """
        is_conn = self.ensure_connected()
        now_ts = int(time.time())

        # Parse measured SDK level
        sdk_level: Optional[int] = None
        sdk_raw = self.properties.get("ro.build.version.sdk")
        if sdk_raw:
            try:
                sdk_level = int(sdk_raw)
            except ValueError:
                pass

        # Check observer package installation via pm (only if connected)
        observer_installed: Optional[bool] = None
        observer_package = os.getenv("ANDROID_OBSERVER_PACKAGE", "com.agentic.pay")
        if is_conn:
            try:
                pm_res = self._run_adb(
                    ["shell", "pm", "list", "packages", observer_package], timeout=3
                )
                observer_installed = observer_package in pm_res.stdout
            except Exception:
                pass

        return {
            "device_id": self.device_id,
            "connected": is_conn,
            "adb_endpoint": f"{self.host}:{self.port}",
            "android_version": self.properties.get("ro.build.version.release"),
            "sdk_level": sdk_level,
            "model": self.properties.get("ro.product.model"),
            "brand": self.properties.get("ro.product.brand"),
            "manufacturer": self.properties.get("ro.product.manufacturer"),
            "sim_state": self.properties.get("gsm.sim.state"),
            "operator": self.properties.get("gsm.operator.alpha"),
            # NOT hardcoded: unknown unless actually measured
            "play_protect_certified": None,
            "play_services_version": None,
            "esim_status": None,
            "observer_service": {
                "package": observer_package,
                "installed": observer_installed,
                "listener_granted": None,
                "status": "not_verified",
                "active_hooks": [],
            },
            "hardware": None,
            "last_heartbeat": None,
            "measured_at": now_ts if is_conn else None,
        }

    def capture_screenshot(self) -> Optional[bytes]:
        """Captures frame from the live Android framebuffer via ADB exec-out screencap."""
        if self.ensure_connected():
            try:
                res = self._run_adb(
                    ["exec-out", "screencap", "-p"], timeout=5
                )
                if res.returncode == 0 and len(res.stdout) > 1024:
                    self.last_screen_bytes = res.stdout.encode("latin-1") if isinstance(res.stdout, str) else res.stdout
                    self.last_screen_ts = int(time.time())
                    return self.last_screen_bytes
            except Exception as e:
                log.debug("ADB screencap failed: %s", e)
        return self.last_screen_bytes

    def send_tap(self, x: int, y: int) -> bool:
        """Sends touch tap at (x, y) coordinates on the Android screen."""
        if self.ensure_connected():
            try:
                res = self._run_adb(
                    ["shell", "input", "tap", str(int(x)), str(int(y))], timeout=3
                )
                return res.returncode == 0
            except Exception as e:
                log.debug("ADB tap failed: %s", e)
        return False

    def send_swipe(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 300) -> bool:
        """Sends swipe gesture from (x1, y1) to (x2, y2)."""
        if self.ensure_connected():
            try:
                res = self._run_adb(
                    ["shell", "input", "swipe", str(int(x1)), str(int(y1)),
                     str(int(x2)), str(int(y2)), str(int(duration_ms))], timeout=3
                )
                return res.returncode == 0
            except Exception as e:
                log.debug("ADB swipe failed: %s", e)
        return False

    def send_key(self, keycode: int) -> bool:
        """Sends Android key event (4=BACK, 3=HOME, 187=APP_SWITCH)."""
        if self.ensure_connected():
            try:
                res = self._run_adb(
                    ["shell", "input", "keyevent", str(int(keycode))], timeout=3
                )
                return res.returncode == 0
            except Exception as e:
                log.debug("ADB keyevent failed: %s", e)
        return False

    def send_text(self, text: str) -> bool:
        """Types text into the active Android focused input."""
        if self.ensure_connected():
            try:
                safe_text = text.replace(" ", "%s").replace("'", "\\'")
                res = self._run_adb(
                    ["shell", "input", "text", safe_text], timeout=3
                )
                return res.returncode == 0
            except Exception as e:
                log.debug("ADB text failed: %s", e)
        return False

    def launch_app(self, package: str) -> bool:
        """Launches Android app by package name."""
        if self.ensure_connected():
            try:
                res = self._run_adb(
                    ["shell", "monkey", "-p", package,
                     "-c", "android.intent.category.LAUNCHER", "1"], timeout=5
                )
                return res.returncode == 0
            except Exception as e:
                log.debug("ADB launch_app failed: %s", e)
        return False


android_bridge = AndroidBridgeService()

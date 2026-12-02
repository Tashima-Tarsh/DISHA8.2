"""Mobilerun Adapter — DISHA 8.2 Android device control via ADB.

Pinned upstream: https://github.com/droidrun/mobilerun.git
Pinned SHA: e34004270a9d7b68824b94a3a5ba6698cefea69d
Branch: main

This adapter connects to the official Android Emulator running on AWS EC2
via ADB over TCP. It provides real device control: screen capture, touch
input, keyboard input, app launching, and device status.

No mock or synthetic mode. All operations are executed against the live
Android OS instance.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from typing import Any, Optional

log = logging.getLogger("mobilerun_adapter")

ADB_HOST = os.getenv("MOBILERUN_ADB_HOST", "127.0.0.1")
ADB_PORT = int(os.getenv("MOBILERUN_ADB_PORT", "5555"))
ADB_BIN = shutil.which("adb") or "adb"


class MobilerunAdapter:
    """Mobilerun adapter for real Android device control via ADB.

    Connects to an Android emulator instance over ADB TCP socket.
    All task executions are performed against the live Android OS.
    """

    def __init__(self, api_base_url: str = "", api_key: str = ""):
        self.api_base_url = api_base_url
        self.api_key = api_key
        self.host = ADB_HOST
        self.port = ADB_PORT
        self._connected = False
        self._last_status_check = 0
        self.bound_merchant = os.getenv("MOBILERUN_BOUND_MERCHANT_ID")
        self.bound_device = os.getenv("MOBILERUN_BOUND_DEVICE_ID")
        self.expected_serial = os.getenv("MOBILERUN_EXPECTED_SERIAL")

    def _run_adb(self, args: list[str], timeout: int = 5) -> subprocess.CompletedProcess:
        cmd = [ADB_BIN, "-s", f"{self.host}:{self.port}"] + args
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

    def _ensure_connected(self) -> bool:
        """Connect ADB client to the Android emulator TCP socket."""
        if not (self.bound_merchant and self.bound_device and self.expected_serial):
            return False
        try:
            res = subprocess.run(
                [ADB_BIN, "connect", f"{self.host}:{self.port}"],
                capture_output=True, text=True, timeout=3,
            )
            output = (res.stdout or "") + (res.stderr or "")
            state = self._run_adb(["get-state"], timeout=3)
            serial = self._run_adb(["shell", "getprop", "ro.serialno"], timeout=3)
            self._connected = state.returncode == 0 and state.stdout.strip() == "device" and serial.returncode == 0 and serial.stdout.strip() == self.expected_serial
            return self._connected
        except Exception as e:
            log.debug("ADB connect failed: %s", e)
            self._connected = False
            return False

    def status(self) -> dict[str, Any]:
        """Return adapter status from a genuine ADB connection check."""
        connected = self._ensure_connected()
        now = int(time.time())
        # Cache connection state for 5 seconds to avoid hammering ADB
        if now - self._last_status_check > 5 or not connected:
            self._last_status_check = now
        return {
            "adapter_name": "mobilerun",
            "configured": bool(self.bound_merchant and self.bound_device and self.expected_serial),
            "reachable": connected,
            "adb_endpoint": f"{self.host}:{self.port}",
            "connected": connected,
            "status": "CONNECTED" if connected else "UNREACHABLE",
        }

    def execute_task(self, task_type: str, task_payload: dict) -> dict[str, Any]:
        """Execute an Android device control task via ADB.

        Supported task types:
          - screen_capture: capture screenshot (returns base64 PNG)
          - tap: tap at (x, y)
          - swipe: swipe from (x1, y1) to (x2, y2)
          - keyevent: send Android keycode
          - text_input: type text into focused field
          - launch_app: launch app by package name
          - device_status: get device connection status
        """
        if not self.bound_device or not self.bound_merchant or task_payload.get("device_id") != self.bound_device or task_payload.get("merchant_id") != self.bound_merchant:
            return {"status": "FAILED", "error_message": "Dedicated runtime binding required", "task_type": task_type}
        if not self._ensure_connected():
            return {
                "status": "FAILED",
                "error_message": "Android device not reachable via ADB",
                "task_type": task_type,
            }

        try:
            if task_type == "screen_capture":
                res = subprocess.run([ADB_BIN, "-s", f"{self.host}:{self.port}", "exec-out", "screencap", "-p"], capture_output=True, timeout=5)
                if res.returncode == 0 and res.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
                    import base64
                    png_bytes = res.stdout if isinstance(res.stdout, bytes) else res.stdout.encode("latin-1")
                    return {
                        "status": "COMPLETED",
                        "screen_data": base64.b64encode(png_bytes).decode("ascii"),
                        "task_type": task_type,
                    }
                return {
                    "status": "FAILED",
                    "error_message": "Screen capture returned no data",
                    "task_type": task_type,
                }

            elif task_type == "tap":
                x = int(task_payload.get("x", 0))
                y = int(task_payload.get("y", 0))
                res = self._run_adb(
                    ["shell", "input", "tap", str(x), str(y)], timeout=3
                )
                return {
                    "status": "COMPLETED" if res.returncode == 0 else "FAILED",
                    "x": x,
                    "y": y,
                    "task_type": task_type,
                }

            elif task_type == "swipe":
                x1 = int(task_payload.get("x1", 0))
                y1 = int(task_payload.get("y1", 0))
                x2 = int(task_payload.get("x2", 0))
                y2 = int(task_payload.get("y2", 0))
                duration = int(task_payload.get("duration_ms", 300))
                res = self._run_adb(
                    ["shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration)],
                    timeout=3,
                )
                return {
                    "status": "COMPLETED" if res.returncode == 0 else "FAILED",
                    "from": [x1, y1],
                    "to": [x2, y2],
                    "task_type": task_type,
                }

            elif task_type == "keyevent":
                keycode = int(task_payload.get("keycode", 3))
                res = self._run_adb(
                    ["shell", "input", "keyevent", str(keycode)], timeout=3
                )
                return {
                    "status": "COMPLETED" if res.returncode == 0 else "FAILED",
                    "keycode": keycode,
                    "task_type": task_type,
                }

            elif task_type == "text_input":
                text = str(task_payload.get("text", ""))
                import shlex
                safe_text = shlex.quote(text.replace(" ", "%s"))
                res = self._run_adb(
                    ["shell", "input", "text", safe_text], timeout=3
                )
                return {
                    "status": "COMPLETED" if res.returncode == 0 else "FAILED",
                    "task_type": task_type,
                }

            elif task_type == "launch_app":
                import re
                package = str(task_payload.get("package", ""))
                if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+", package):
                    return {"status": "FAILED", "error_message": "Invalid package", "task_type": task_type}
                res = self._run_adb(
                    ["shell", "monkey", "-p", package,
                     "-c", "android.intent.category.LAUNCHER", "1"],
                    timeout=5,
                )
                return {
                    "status": "COMPLETED" if res.returncode == 0 else "FAILED",
                    "package": package,
                    "task_type": task_type,
                }

            elif task_type == "device_status":
                res = self._run_adb(["shell", "getprop", "ro.build.version.release"], timeout=3)
                version = res.stdout.strip() if res.returncode == 0 else "unknown"
                return {
                    "status": "COMPLETED",
                    "connected": True,
                    "android_version": version,
                    "adb_endpoint": f"{self.host}:{self.port}",
                    "task_type": task_type,
                }

            else:
                return {
                    "status": "FAILED",
                    "error_message": f"Unknown task type: {task_type}",
                    "task_type": task_type,
                }

        except Exception as exc:
            log.debug("Task execution failed: %s", exc)
            return {
                "status": "FAILED",
                "error_message": str(exc),
                "task_type": task_type,
            }


mobilerun_adapter = MobilerunAdapter()

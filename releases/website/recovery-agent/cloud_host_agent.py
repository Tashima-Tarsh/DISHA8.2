"""
Agentic Pay - Cloud-Native Android Workspace Host Agent

Runs inside a managed Linux container or VM alongside the Android runtime.
Responsibilities:
1. Manage cloud Android runtime (Redroid container or QEMU/KVM emulator)
2. Ensure ADB connection and auto-install/supervise DISHA Android Observer APK
3. Stream Android display securely via WebSocket or WebRTC
4. Redact/blur screen frames when sensitive input (PIN/passwords) is focused
5. Inject user input (touch, swipe, keyevent, text) with sub-50ms latency
6. Expose REST & WebSocket health monitoring, telemetry, and session management
"""

import asyncio
import base64
import json
import logging
import os
import re
import shutil
import subprocess
import time
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# Configuration & Environment
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(level=LOG_LEVEL, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("cloud_host_agent")

ADB_PATH = os.getenv("ADB_PATH", shutil.which("adb") or "adb")
SCRCPY_PATH = os.getenv("SCRCPY_PATH", shutil.which("scrcpy") or "scrcpy")
DEVICE_SERIAL = os.getenv("ANDROID_SERIAL", "emulator-5554")
OBSERVER_APK_PATH = os.getenv("OBSERVER_APK_PATH", "/opt/disha/ObserverApp.apk")
OBSERVER_PACKAGE = "com.agentic.pay.connectivitytest"
OBSERVER_SERVICE = f"{OBSERVER_PACKAGE}/.WorkerService"
OBSERVER_LISTENER = f"{OBSERVER_PACKAGE}/.UpiPaymentObserver"

HOST_TOKEN = os.getenv("HOST_AGENT_TOKEN", "")
DEVICE_ID = os.getenv("ANDROID_DEVICE_ID", "AgenticMobile0001")
TENANT_ID = os.getenv("ANDROID_TENANT_ID", "shop-0001")
MAX_FPS = int(os.getenv("STREAM_MAX_FPS", "24"))
STREAM_BITRATE = os.getenv("STREAM_BITRATE", "2M")
STREAM_MAX_SIZE = int(os.getenv("STREAM_MAX_SIZE", "1024"))

# Sensitive screen activity patterns to automatically redact/shield from stream
SENSITIVE_FOCUS_PATTERNS = [
    re.compile(r"pin", re.IGNORECASE),
    re.compile(r"password", re.IGNORECASE),
    re.compile(r"credential", re.IGNORECASE),
    re.compile(r"biometric", re.IGNORECASE),
    re.compile(r"keyguard", re.IGNORECASE),
    re.compile(r"auth", re.IGNORECASE),
]


class InputCommand(BaseModel):
    action: str = Field(..., description="Action: tap, swipe, key, text, back, home, recent, power")
    x: Optional[int] = None
    y: Optional[int] = None
    x1: Optional[int] = None
    y1: Optional[int] = None
    x2: Optional[int] = None
    y2: Optional[int] = None
    duration: Optional[int] = 300
    keycode: Optional[str] = None
    text: Optional[str] = None


class CloudAndroidManager:
    """Manages cloud ADB connection, emulator status, scrcpy capture, and APK supervision."""

    def __init__(self, adb_path: str = ADB_PATH, serial: str = DEVICE_SERIAL):
        self.adb = adb_path
        self.serial = serial
        self.scrcpy_proc: Optional[subprocess.Popen] = None
        self.start_time = time.time()
        self.is_sensitive_focused = False
        self.last_foreground_app = "unknown"

    def run_adb(self, *args: str, timeout: float = 10.0) -> subprocess.CompletedProcess:
        """Execute an ADB command against the designated device."""
        cmd = [self.adb, "-s", self.serial] + list(args) if self.serial else [self.adb] + list(args)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

    def is_connected(self) -> bool:
        """Check if ADB can communicate with the Android device."""
        try:
            res = subprocess.run([self.adb, "devices"], capture_output=True, text=True, timeout=5.0)
            if self.serial:
                return f"{self.serial}\tdevice" in res.stdout
            return "\tdevice" in res.stdout
        except Exception as e:
            log.warning("ADB devices check failed: %s", e)
            return False

    def is_boot_completed(self) -> bool:
        """Check if Android OS has fully completed boot."""
        try:
            res = self.run_adb("shell", "getprop", "sys.boot_completed", timeout=5.0)
            return res.stdout.strip() == "1"
        except Exception:
            return False

    def get_device_status(self) -> Dict[str, Any]:
        """Collect real-time health, battery, storage, and app focus status."""
        connected = self.is_connected()
        if not connected:
            return {
                "device_id": DEVICE_ID,
                "tenant_id": TENANT_ID,
                "connected": False,
                "state": "OFFLINE",
                "uptime_seconds": round(time.time() - self.start_time),
                "sensitive_redacted": False,
            }

        booted = self.is_boot_completed()
        battery_level = None
        storage_free_mb = None
        foreground = "unknown"

        try:
            batt_res = self.run_adb("shell", "dumpsys", "battery", timeout=5.0)
            for line in batt_res.stdout.splitlines():
                if "level:" in line:
                    battery_level = int(line.split(":", 1)[1].strip())
                    break
        except Exception:
            pass

        try:
            df_res = self.run_adb("shell", "df", "-m", "/data", timeout=5.0)
            lines = df_res.stdout.strip().splitlines()
            if len(lines) >= 2:
                parts = lines[1].split()
                if len(parts) >= 4:
                    storage_free_mb = int(parts[3])
        except Exception:
            pass

        try:
            focus_res = self.run_adb("shell", "dumpsys", "window", "windows", timeout=5.0)
            for line in focus_res.stdout.splitlines():
                if "mCurrentFocus" in line or "mFocusedApp" in line:
                    foreground = line.strip()
                    break
        except Exception:
            pass

        self.last_foreground_app = foreground
        self.is_sensitive_focused = any(p.search(foreground) for p in SENSITIVE_FOCUS_PATTERNS)

        return {
            "device_id": DEVICE_ID,
            "tenant_id": TENANT_ID,
            "connected": True,
            "state": "BOOTED" if booted else "BOOTING",
            "boot_completed": booted,
            "battery_level": battery_level,
            "storage_free_mb": storage_free_mb,
            "foreground": foreground,
            "sensitive_redacted": self.is_sensitive_focused,
            "uptime_seconds": round(time.time() - self.start_time),
            "observer_installed": self.is_observer_installed(),
            "observer_running": self.is_observer_running(),
        }

    def is_observer_installed(self) -> bool:
        """Check if DISHA Android Observer APK is installed."""
        try:
            res = self.run_adb("shell", "pm", "path", OBSERVER_PACKAGE, timeout=5.0)
            return "package:" in res.stdout
        except Exception:
            return False

    def is_observer_running(self) -> bool:
        """Check if WorkerService or HeartbeatService is currently active."""
        try:
            res = self.run_adb("shell", "dumpsys", "activity", "services", OBSERVER_PACKAGE, timeout=5.0)
            return "ServiceRecord" in res.stdout
        except Exception:
            return False

    def ensure_observer_running(self) -> bool:
        """Ensure the Observer APK is installed, granted notification access, and running."""
        if not self.is_connected() or not self.is_boot_completed():
            return False

        # Install APK if missing and path exists
        if not self.is_observer_installed():
            if os.path.isfile(OBSERVER_APK_PATH):
                log.info("Installing Observer APK from %s...", OBSERVER_APK_PATH)
                self.run_adb("install", "-r", "-g", OBSERVER_APK_PATH, timeout=60.0)
            else:
                log.warning("Observer APK file not found at %s", OBSERVER_APK_PATH)

        # Grant notification listener access
        self.run_adb("shell", "cmd", "notification", "set_notification_listener_access_granted", OBSERVER_LISTENER, "1")

        # Start the foreground worker service
        if not self.is_observer_running():
            log.info("Starting Observer Foreground Service (%s)...", OBSERVER_SERVICE)
            self.run_adb("shell", "am", "start-foreground-service", "-n", OBSERVER_SERVICE)

        return self.is_observer_running()

    def inject_input(self, cmd: InputCommand) -> bool:
        """Inject user interaction into the Android runtime via ADB."""
        if not self.is_connected():
            return False

        action = cmd.action.lower()
        try:
            if action == "tap" and cmd.x is not None and cmd.y is not None:
                self.run_adb("shell", "input", "tap", str(cmd.x), str(cmd.y), timeout=3.0)
            elif action == "swipe" and all(v is not None for v in (cmd.x1, cmd.y1, cmd.x2, cmd.y2)):
                self.run_adb("shell", "input", "swipe", str(cmd.x1), str(cmd.y1), str(cmd.x2), str(cmd.y2), str(cmd.duration or 300), timeout=5.0)
            elif action == "text" and cmd.text:
                # Escape spaces for shell input
                safe_text = cmd.text.replace(" ", "%s")
                self.run_adb("shell", "input", "text", safe_text, timeout=4.0)
            elif action == "key" and cmd.keycode:
                self.run_adb("shell", "input", "keyevent", str(cmd.keycode), timeout=3.0)
            elif action == "back":
                self.run_adb("shell", "input", "keyevent", "KEYCODE_BACK", timeout=3.0)
            elif action == "home":
                self.run_adb("shell", "input", "keyevent", "KEYCODE_HOME", timeout=3.0)
            elif action == "recent":
                self.run_adb("shell", "input", "keyevent", "KEYCODE_APP_SWITCH", timeout=3.0)
            elif action == "power":
                self.run_adb("shell", "input", "keyevent", "KEYCODE_POWER", timeout=3.0)
            else:
                log.warning("Unrecognized input action: %s", action)
                return False
            return True
        except Exception as e:
            log.error("Input injection error: %s", e)
            return False

    def start_scrcpy_stream(self) -> Optional[subprocess.Popen]:
        """Start headless scrcpy session outputting raw stream."""
        if self.scrcpy_proc and self.scrcpy_proc.poll() is None:
            return self.scrcpy_proc

        if not shutil.which(SCRCPY_PATH) and not os.path.exists(SCRCPY_PATH):
            log.warning("scrcpy executable not found at %s. Streaming will fallback to screencap.", SCRCPY_PATH)
            return None

        log.info("Starting headless scrcpy stream (size=%s, fps=%s)...", STREAM_MAX_SIZE, MAX_FPS)
        cmd = [
            SCRCPY_PATH,
            "-s", self.serial,
            "-m", str(STREAM_MAX_SIZE),
            "-b", STREAM_BITRATE,
            "--max-fps", str(MAX_FPS),
            "--no-audio",
            "--no-control",
            "--no-video-playback",
            "--record", "-",
            "--format", "mkv",
        ]
        try:
            self.scrcpy_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            return self.scrcpy_proc
        except Exception as e:
            log.error("Failed to launch scrcpy: %s", e)
            return None

    def capture_screencap(self) -> Optional[bytes]:
        """Fallback lightweight screenshot capture via ADB."""
        try:
            res = subprocess.run([self.adb, "-s", self.serial, "exec-out", "screencap", "-p"],
                                 capture_output=True, timeout=5.0)
            if res.returncode == 0 and res.stdout:
                return res.stdout
        except Exception:
            pass
        return None


# Global Manager
manager = CloudAndroidManager()

@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(supervisor_watchdog_loop())
    try:
        yield
    finally:
        task.cancel()

# FastAPI App
app = FastAPI(title="DISHA 8.2 Cloud Android Workspace Agent", version="8.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def verify_auth(request: Request) -> bool:
    """Validate bearer token if HOST_TOKEN is configured."""
    if not HOST_TOKEN:
        return True
    auth = request.headers.get("Authorization", "")
    token = request.query_params.get("token", "")
    if auth.startswith("Bearer "):
        token = auth.split(" ", 1)[1]
    return token == HOST_TOKEN


@app.get("/healthz")
def healthz():
    """Liveness probe for ECS, Kubernetes, and load balancers."""
    connected = manager.is_connected()
    booted = manager.is_boot_completed() if connected else False
    return JSONResponse(
        status_code=200 if connected else 503,
        content={
            "ok": connected,
            "connected": connected,
            "boot_completed": booted,
            "device_id": DEVICE_ID,
            "tenant_id": TENANT_ID,
            "uptime_seconds": round(time.time() - manager.start_time),
        }
    )


@app.get("/android/status")
def get_status(request: Request):
    """Retrieve full device telemetry and state."""
    if not verify_auth(request):
        raise HTTPException(401, "Unauthorized")
    return manager.get_device_status()


@app.post("/android/input")
def inject_input(cmd: InputCommand, request: Request):
    """Inject touch/keyboard input into the remote Android workspace."""
    if not verify_auth(request):
        raise HTTPException(401, "Unauthorized")
    success = manager.inject_input(cmd)
    return {"ok": success}


@app.post("/android/observer/ensure")
def ensure_observer(request: Request):
    """Ensure DISHA Observer APK is installed and listening."""
    if not verify_auth(request):
        raise HTTPException(401, "Unauthorized")
    running = manager.ensure_observer_running()
    return {"ok": running, "running": running}


@app.get("/android/screenshot")
def get_screenshot(request: Request):
    """Return single frame screenshot encoded as base64."""
    if not verify_auth(request):
        raise HTTPException(401, "Unauthorized")
    if manager.is_sensitive_focused:
        return JSONResponse({"redacted": True, "data": None, "message": "Sensitive payment screen shielded"})
    frame = manager.capture_screencap()
    if not frame:
        raise HTTPException(503, "Failed to capture screen")
    return {
        "redacted": False,
        "format": "image/png",
        "data": base64.b64encode(frame).decode("ascii"),
        "timestamp": int(time.time() * 1000)
    }


@app.websocket("/android/stream")
async def websocket_stream(websocket: WebSocket):
    """WebSocket stream emitting display frames and status updates to frontend."""
    token = websocket.query_params.get("token")
    if HOST_TOKEN and token != HOST_TOKEN:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    await websocket.accept()
    log.info("WebSocket stream client connected (%s)", websocket.client)

    # Send initial status
    status = manager.get_device_status()
    await websocket.send_text(json.dumps({"type": "device_status", **status}))

    proc = manager.start_scrcpy_stream()

    try:
        if proc and proc.stdout:
            while True:
                # If sensitive screen is active, do not stream frames
                if manager.is_sensitive_focused:
                    await websocket.send_text(json.dumps({
                        "type": "shield",
                        "message": "Sensitive payment entry active (screen redacted)",
                        "timestamp": int(time.time() * 1000)
                    }))
                    await asyncio.sleep(0.5)
                    continue

                chunk = proc.stdout.read(8192)
                if chunk:
                    # Stream binary frame chunks directly
                    await websocket.send_bytes(chunk)
                else:
                    await asyncio.sleep(0.01)
        else:
            # Fallback frame polling mode via screencap
            while True:
                if manager.is_sensitive_focused:
                    await websocket.send_text(json.dumps({
                        "type": "shield",
                        "message": "Sensitive payment entry active (screen redacted)",
                        "timestamp": int(time.time() * 1000)
                    }))
                else:
                    frame = manager.capture_screencap()
                    if frame:
                        await websocket.send_text(json.dumps({
                            "type": "screen_frame",
                            "format": "image/png",
                            "data": base64.b64encode(frame).decode("ascii"),
                            "timestamp": int(time.time() * 1000)
                        }))
                await asyncio.sleep(1.0 / max(1, min(MAX_FPS, 10)))
    except WebSocketDisconnect:
        log.info("WebSocket stream client disconnected")
    except Exception as e:
        log.error("Streaming error: %s", e)


@app.websocket("/android/control")
async def websocket_control(websocket: WebSocket):
    """Bi-directional low-latency control channel for touch and key gestures."""
    token = websocket.query_params.get("token")
    if HOST_TOKEN and token != HOST_TOKEN:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    await websocket.accept()
    log.info("WebSocket control client connected")

    try:
        while True:
            msg = await websocket.receive_text()
            try:
                data = json.loads(msg)
                cmd = InputCommand(**data)
                manager.inject_input(cmd)
            except Exception as ex:
                log.warning("Invalid input payload: %s", ex)
    except WebSocketDisconnect:
        log.info("WebSocket control client disconnected")


async def supervisor_watchdog_loop():
    """Background task supervising ADB connection, Observer health, and focus tracking."""
    log.info("Starting Cloud Android supervisor watchdog loop...")
    while True:
        try:
            if manager.is_connected() and manager.is_boot_completed():
                manager.ensure_observer_running()
                # Update status and detect sensitive screens
                manager.get_device_status()
        except Exception as e:
            log.warning("Supervisor watchdog iteration error: %s", e)
        await asyncio.sleep(10.0)


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8081"))
    uvicorn.run("cloud_host_agent:app", host="0.0.0.0", port=port, log_level="info")

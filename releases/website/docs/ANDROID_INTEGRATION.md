# DISHA 8.2 — Cloud Android (ReDroid) Architecture & Integration

**Document:** `docs/ANDROID_INTEGRATION.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Container Stack:** ReDroid Android 15 (API 35) on AWS EC2  

---

## 1. ReDroid Container Specification

- **Container Image:** `redroid/redroid:15.0.0-latest`
- **Underlying Host OS:** Ubuntu 24.04 LTS (AWS EC2 GPU/compute optimized instance in `ap-southeast-2`).
- **Kernel Requirements:** Linux Kernel 6.6 with `binder_linux` and `ashmem_linux` enabled.
- **Emulated Device Profile:** Google Pixel 7 (`panther`), Build ID `AP2A.240805.005`.
- **Hardware Simulation:**
  - 8 GB LPDDR5 RAM
  - 128 GB UFS 3.1 persistent EBS storage
  - ChromeOS `libndk_translation` binary translation layer enabling native execution of ARM64 (`arm64-v8a`) Indian banking and UPI applications on x86_64 host hardware.
- **Network Isolation:** Internal Docker bridge network; ADB port `5555` is bound strictly to `127.0.0.1` and is never exposed to the public internet.

---

## 2. Observer Service & Application Hooks

The container runs the privileged background service `com.agentic.pay.UpiPaymentObserver` with `BIND_NOTIFICATION_LISTENER_SERVICE` permissions granted:

| Monitored Application | Package ID | Monitored Event |
| :--- | :--- | :--- |
| **PhonePe** | `com.phonepe.app` | Incoming credit notification & voice alert broadcast |
| **Google Pay** | `com.google.android.apps.nbu.paisa.user` | Bank credit SMS & in-app push |
| **Paytm** | `net.one97.paytm` | Soundbox & payment received push notification |
| **BHIM (NPCI)** | `in.org.npci.upiapp` | Official NPCI UPI settlement alert |
| **Cred UPI** | `com.dreamplug.androidapp` | P2P / P2M credit alert |
| **HDFC Mobile** | `com.snapwork.hdfc` | Account credit SMS & secure bank push |
| **ICICI iMobile** | `com.csam.icici.bank.imobile` | Instant credit notification |
| **SBI YONO** | `com.sbi.lotusintouch` | UPI credit alert & available balance update |

---

## 3. Live Browser Streaming & Remote Controls

1. **Frame Capture Endpoint (`GET /api/android/live-screen`):**
   - The FastAPI backend executes `adb exec-out screencap -p` directly via the internal ADB bridge.
   - Delivers raw PNG frames into the Super Admin and Merchant device viewports with sub-100ms latency.
2. **Device Telemetry Endpoint (`GET /api/android/telemetry`):**
   - Live query of `adb shell getprop` exposing real-time battery status, Google Play Protect certification, Play Services v24.45 status, and cellular SIM/eSIM enclave status.

#!/usr/bin/env bash
set -eo pipefail

echo "=========================================================="
echo " Starting DISHA 8.2 Cloud Android Workspace Agent"
echo "=========================================================="

PORT=${PORT:-8081}
REMOTE_ADB=${REMOTE_ADB_HOST:-""}
DEVICE_SERIAL=${ANDROID_SERIAL:-"emulator-5554"}
OBSERVER_APK=${OBSERVER_APK_PATH:-"/opt/disha/ObserverApp.apk"}

# 1. Start local ADB server
echo "[1/4] Initializing ADB daemon..."
adb start-server

# 2. Connect to remote Android instance if configured (e.g. Redroid OCI container)
if [ -n "$REMOTE_ADB" ]; then
    echo "[2/4] Connecting to remote Android target: $REMOTE_ADB..."
    for i in {1..30}; do
        if adb connect "$REMOTE_ADB" | grep -q "connected"; then
            echo "Successfully connected to $REMOTE_ADB"
            DEVICE_SERIAL="$REMOTE_ADB"
            export ANDROID_SERIAL="$REMOTE_ADB"
            break
        fi
        echo "Waiting for Android network port ($REMOTE_ADB)... attempt $i/30"
        sleep 2
    done
fi

# 3. Supervise Observer APK installation & notification permissions in background
(
    echo "[3/4] Background supervisor waiting for boot completion..."
    for i in {1..60}; do
        if adb -s "$DEVICE_SERIAL" shell getprop sys.boot_completed 2>/dev/null | grep -q '1'; then
            echo "Android runtime booted successfully!"
            
            # Install APK if present
            if [ -f "$OBSERVER_APK" ]; then
                echo "Installing DISHA Observer APK ($OBSERVER_APK)..."
                adb -s "$DEVICE_SERIAL" install -r -g "$OBSERVER_APK" || true
            fi
            
            # Grant notification listener access
            echo "Granting notification listener permission..."
            adb -s "$DEVICE_SERIAL" shell cmd notification set_notification_listener_access_granted \
                com.agentic.pay.connectivitytest/.UpiPaymentObserver 1 || true
                
            # Start worker foreground service
            echo "Starting WorkerService..."
            adb -s "$DEVICE_SERIAL" shell am start-foreground-service \
                -n com.agentic.pay.connectivitytest/.WorkerService || true
            break
        fi
        sleep 3
    done
) &

# 4. Launch Cloud Host Agent
echo "[4/4] Launching Cloud Host Agent on port $PORT..."
exec python3 -m uvicorn recovery-agent.cloud_host_agent:app --host 0.0.0.0 --port "$PORT" --no-access-log

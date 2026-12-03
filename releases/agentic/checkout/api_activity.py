"""Process-local aggregate HTTP activity; never stores request or customer data."""
import time
from collections import defaultdict
from threading import Lock

WINDOW_SECONDS = 60
BUCKET_SECONDS = 5

def api_category(path):
    for fragments, label in (
        (("/checkout",), "Live Checkout"),
        (("/email-observer",), "Email Observer"),
        (("/android", "/devices"), "Cloud Android Fleet"),
        (("/merchant", "/onboarding"), "Merchant Workspace"),
        (("/n8n", "/workflow"), "Workflow Engine"),
        (("/aws", "/system"), "Cloud Infrastructure"),
        (("/superadmin", "/owner"), "Super Admin Core"),
        (("/dacp",), "Adapter Control Plane"),
    ):
        if any(fragment in path for fragment in fragments):
            return label
    return "General API"

class ApiActivity:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = Lock()
        self._buckets = {}

    def _prune(self, tick):
        for key in list(self._buckets):
            if key <= tick - WINDOW_SECONDS // BUCKET_SECONDS:
                del self._buckets[key]

    def record(self, template, status, elapsed_ms):
        if not template.startswith("/api/") or template == "/api/superadmin/api-telemetry":
            return
        tick = int(self._clock() // BUCKET_SECONDS)
        with self._lock:
            self._prune(tick)
            bucket = self._buckets.setdefault(tick, {})
            entry = bucket.setdefault(api_category(template), [0, 0, 0, 0.0])
            entry[0] += 1
            entry[1] += int(400 <= status < 500)
            entry[2] += int(status >= 500)
            entry[3] += max(0.0, elapsed_ms)

    def snapshot(self):
        totals = defaultdict(lambda: [0, 0, 0, 0.0])
        recent = defaultdict(int)
        with self._lock:
            tick = int(self._clock() // BUCKET_SECONDS)
            self._prune(tick)
            for key, bucket in self._buckets.items():
                for category, values in bucket.items():
                    for index, value in enumerate(values):
                        totals[category][index] += value
                    if key >= tick - 1:
                        recent[category] += values[0]
        return {"scope": "single_api_process", "window_seconds": WINDOW_SECONDS,
                "sampled_at": int(time.time()), "groups": [
            {"category": k, "requests": v[0], "recent_requests": recent[k],
             "client_errors": v[1], "server_errors": v[2],
             "mean_response_ms": round(v[3]/v[0], 1)}
            for k, v in sorted(totals.items()) if v[0]
        ]}

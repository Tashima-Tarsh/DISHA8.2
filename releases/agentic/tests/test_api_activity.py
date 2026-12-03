from checkout.api_activity import ApiActivity

def test_activity_aggregates_only_and_expires():
    ticks = [100.0]
    activity = ApiActivity(clock=lambda: ticks[0])
    activity.record("/api/example/{item}", 200, 12)
    activity.record("/api/example/{item}", 503, 18)
    activity.record("/api/superadmin/api-telemetry", 200, 1)
    activity.record("/public", 200, 1)
    rows = activity.snapshot()["groups"]
    assert rows == [{"category":"General API","requests":2,"recent_requests":2,
                     "client_errors":0,"server_errors":1,"mean_response_ms":15.0}]
    ticks[0] += 65
    assert activity.snapshot()["groups"] == []

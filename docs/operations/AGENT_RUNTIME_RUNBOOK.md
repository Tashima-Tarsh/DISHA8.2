# DISHA 8.2 — Agent Runtime Runbook

## Purpose

Operational runbook for managing agent runtime adapters in the DISHA 8.2 Agentic Pay ecosystem. Covers adapter lifecycle, health monitoring, incident response, and rollback procedures.

## Adapter Lifecycle

### 1. Register an Adapter

```
POST /api/dacp/adapters/register
{
  "adapter_name": "paperclip",
  "display_name": "Paperclip AI",
  "framework": "paperclip",
  "purpose": "Company and Employee Management Hierarchy",
  "upstream_url": "https://api.paperclip.example.com",
  "pinned_sha": "dadbc495b3cbdc171fddc40d09aafcc3e9206305",
  "boundary_mode": "Pinned Adapter",
  "license_reviewed": false
}
```

### 2. Configure an Adapter

```
POST /api/dacp/adapters/configure
{
  "adapter_name": "paperclip",
  "api_base_url": "https://api.paperclip.example.com",
  "api_key": "<secret>",
  "auth_mode": "BEARER",
  "enabled": true
}
```

### 3. Enable an Adapter

```
POST /api/dacp/adapters/enable
{
  "adapter_name": "paperclip"
}
```

This transitions the adapter to `CONNECTING` state. A real health check must succeed before it becomes `CONNECTED`.

### 4. Record a Health Check

```
POST /api/dacp/adapters/paperclip/health
{
  "state": "CONNECTED",
  "health_ok": true,
  "latency_ms": 45
}
```

### 5. Disable an Adapter

```
POST /api/dacp/adapters/disable
{
  "adapter_name": "paperclip",
  "reason": "Maintenance window"
}
```

### 6. Revoke an Adapter

```
POST /api/dacp/adapters/revoke
{
  "adapter_name": "paperclip"
}
```

Clears all configuration and returns the adapter to `NOT_CONFIGURED`.

## Health Monitoring

### Check Adapter State

```
GET /api/dacp/adapters/{adapter_name}/validate
```

Returns `connectable: true` only when `state` is `CONNECTED` or `DEGRADED` and `configured` is true.

### View Health History

```
GET /api/dacp/adapters/{adapter_name}/health-history?limit=50
```

Returns recent health check results with latency and error messages.

## Incident Response

### Adapter Unreachable

1. Check `GET /api/dacp/adapters/{name}` — state should be `UNREACHABLE`
2. View `GET /api/dacp/adapters/{name}/health-history` — look for error messages
3. Verify upstream URL and network connectivity
4. If transient, adapter will auto-recover on next health check
5. If persistent, disable adapter: `POST /api/dacp/adapters/disable` with reason

### Authentication Failure

1. Check health history for `AUTH_FAILED` state
2. Rotate API key: `POST /api/dacp/adapters/configure` with new key
3. Re-enable: `POST /api/dacp/adapters/enable`

### Rate Limiting

1. Check health history for `RATE_LIMITED` state
2. Reduce health check frequency
3. Implement exponential backoff on task execution

## Rollback Procedure

### Rollback Adapter Configuration

```
POST /api/dacp/adapters/revoke
{
  "adapter_name": "{adapter_name}"
}
```

Then re-register with the previous known-good configuration.

### Rollback DACP Schema

DACP tables are created via `metadata.create_all()` in `agentic_app.py` lifespan. To rollback, drop the `ap_dacp_*` tables from the PostgreSQL database.

## Disabled Adapters

| Adapter | Reason | Re-enable Criteria |
|---|---|---|
| hermes-agent | Disabled in production | Contract tests pass, license review complete, comparative evaluation passed |
| open_autoglm | Disabled in production | Security review passed, reliability demonstrated, practical value shown |

## Observability

- All DACP operations recorded in `ap_dacp_integration_audit_events`
- Health checks recorded in `ap_dacp_adapter_health_history`
- Execution jobs tracked in `ap_dacp_execution_jobs` with retry and dead-letter
- Observations tracked in `ap_dacp_observation_provenance` with consumption status

## Security

- All endpoints require `require_owner` authentication
- Agent roles enforced by Agency-Agents RBAC
- `can_declare_settlement()` returns `False` for all roles — DAACE is the sole collection authority
- No adapter may independently mark payments successful
- Cross-tenant access prohibited

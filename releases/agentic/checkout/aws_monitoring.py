"""Owner telemetry through a dedicated read-only role."""
import os
import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Lock
from typing import Optional

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

REGION = "ap-southeast-2"
ACCOUNT = "602322433189"
ROLE = f"arn:aws:iam::{ACCOUNT}:role/DISHA8-2-Production-Monitoring"
CONFIG = Config(connect_timeout=2, read_timeout=4, retries={"total_max_attempts": 1})
_CACHE = {}
_LOCKS = {name: Lock() for name in ("_inventory", "_billing", "_credits")}
_ERRORS = (BotoCoreError, ClientError, ValueError, KeyError, ArithmeticError)


def _session():
    if os.getenv("DISHA_AWS_MONITORING_ROLE_ARN") != ROLE:
        raise ValueError("Monitoring role is not configured")
    credentials = boto3.client("sts", region_name=REGION, config=CONFIG).assume_role(
        RoleArn=ROLE, RoleSessionName="disha-owner-telemetry", DurationSeconds=900
    )["Credentials"]
    return boto3.Session(
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
    )


def _client(session, service, region=REGION):
    return session.client(service, region_name=region, config=CONFIG)


def _reason(error):
    if isinstance(error, ClientError):
        return error.response.get("Error", {}).get("Code", "AWS_REQUEST_FAILED")
    return type(error).__name__


def _cached(load, lifetime):
    with _LOCKS[load.__name__]:
        stamp = time.monotonic()
        entry = _CACHE.get(load)
        if entry and stamp < entry[0]:
            return entry[1]
        try:
            value = load(_session())
        except _ERRORS as error:
            value = {"status": "UNAVAILABLE", "reason": _reason(error)}
        ttl = min(lifetime, 60) if value["status"] == "UNAVAILABLE" else lifetime
        _CACHE[load] = (time.monotonic() + ttl, value)
        return value


def _amount(periods):
    values = [period["Total"]["UnblendedCost"] for period in periods]
    units = {value["Unit"] for value in values}
    if len(units) != 1 or not re.fullmatch(r"[A-Z]{3}", next(iter(units))):
        raise ValueError("Missing or inconsistent billing currency")
    total = sum((Decimal(value["Amount"]) for value in values), Decimal(0))
    if not total.is_finite():
        raise ValueError("Invalid billing amount")
    return float(total), next(iter(units))


def _billing(session):
    today = datetime.now(timezone.utc).date()
    start = today.replace(day=1)
    end = today + timedelta(days=1)
    ce = _client(session, "ce", "us-east-1")
    query = {
        "TimePeriod": {"Start": start.isoformat(), "End": end.isoformat()},
        "Granularity": "MONTHLY",
        "Metrics": ["UnblendedCost"],
    }
    net, currency = _amount(ce.get_cost_and_usage(**query)["ResultsByTime"])
    gross, gross_currency = _amount(ce.get_cost_and_usage(
        **query, Filter={"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit"]}}}
    )["ResultsByTime"])
    if currency != gross_currency:
        raise ValueError("Inconsistent billing currency")
    return {
        "status": "QUERIED", "currency": currency, "monthly_cost": gross,
        "monthly_cost_usd": net if currency == "USD" else None,
        "credit_adjusted_cost": net, "period": f"{start} to {today}",
        "last_updated": int(time.time()), "source": "AWS Cost Explorer",
    }


def _credits(session):
    plan = _client(session, "freetier", "us-east-1").get_account_plan_state()
    if plan.get("accountId") != ACCOUNT:
        raise ValueError("Monitoring account mismatch")
    balance = plan.get("accountPlanRemainingCredits") or {}
    expiry = plan.get("accountPlanExpirationDate")
    return {
        "status": "QUERIED", "remaining_credits": balance.get("amount"),
        "remaining_credits_usd": balance.get("amount") if balance.get("unit") == "USD" else None,
        "currency": balance.get("unit"), "credit_expiry": expiry.isoformat() if expiry else None,
        "plan_status": plan.get("accountPlanStatus"), "plan_type": plan.get("accountPlanType"),
        "last_updated": int(time.time()),
    }


def _inventory(session):
    resources = []
    errors = {}

    def add(name, kind, arn, status, region=REGION):
        resources.append({"resource_id": arn, "name": name, "type": kind, "arn": arn,
                          "status": status, "region": region})

    try:
        ecs = _client(session, "ecs")
        for page in ecs.get_paginator("list_clusters").paginate():
            for arn in page["clusterArns"]:
                cluster = ecs.describe_clusters(clusters=[arn])["clusters"][0]
                add(cluster["clusterName"], "AWS::ECS::Cluster", arn, cluster["status"])
                for page_services in ecs.get_paginator("list_services").paginate(cluster=arn):
                    services = page_services["serviceArns"]
                    for start in range(0, len(services), 10):
                        batch = ecs.describe_services(cluster=arn, services=services[start:start + 10])
                        if batch.get("failures"):
                            errors["ecs"] = "PARTIAL_SERVICE_DISCOVERY"
                        for service in batch["services"]:
                            status = f'{service["status"]} | {service["runningCount"]}/{service["desiredCount"]} running'
                            add(service["serviceName"], "AWS::ECS::Service", service["serviceArn"], status)
    except _ERRORS + (IndexError,) as error:
        errors["ecs"] = _reason(error)

    try:
        rds = _client(session, "rds")
        for page in rds.get_paginator("describe_db_instances").paginate():
            for db in page["DBInstances"]:
                add(db["DBInstanceIdentifier"], "AWS::RDS::DBInstance", db["DBInstanceArn"], db["DBInstanceStatus"])
    except _ERRORS as error:
        errors["rds"] = _reason(error)

    try:
        cdn = _client(session, "cloudfront", "us-east-1")
        for page in cdn.get_paginator("list_distributions").paginate():
            for distribution in page.get("DistributionList", {}).get("Items", []):
                status = distribution["Status"] if distribution["Enabled"] else "Disabled"
                add(distribution["Id"], "AWS::CloudFront::Distribution", distribution["ARN"], status, "global")
    except _ERRORS as error:
        errors["cloudfront"] = _reason(error)

    return {
        "status": ("PARTIAL" if resources else "UNAVAILABLE") if errors else "QUERIED",
        "resources": resources, "errors": errors,
        "last_updated": int(time.time()) if resources or not errors else None,
    }


def inventory():
    return _cached(_inventory, 120)


def billing():
    return _cached(_billing, 21600)


def credits():
    return _cached(_credits, 900)


# ---------------------------------------------------------------------------
# Observer control-plane CloudWatch metrics
# ---------------------------------------------------------------------------

OBSERVER_NAMESPACE = "DISHA82/Observer"


def put_observer_metrics(metric_data: list[dict]) -> dict:
    """Publish connector/observer health metrics to CloudWatch.

    Each metric_data entry: {MetricName, Dimensions, Value, Unit, Timestamp?}.
    Dimensions must include MerchantId and ConnectorMode for tenant isolation.
    Returns the CloudWatch response or an unavailable status when the
    monitoring role is not configured.
    """
    if os.getenv("DISHA_AWS_MONITORING_ROLE_ARN") != ROLE:
        return {"status": "UNAVAILABLE", "reason": "Monitoring role not configured"}
    try:
        session = _session()
        cw = _client(session, "cloudwatch")
        # CloudWatch accepts max 20 metrics per call.
        for start in range(0, len(metric_data), 20):
            batch = metric_data[start:start + 20]
            cw.put_metric_data(Namespace=OBSERVER_NAMESPACE, MetricData=batch)
        return {"status": "QUERIED", "published": len(metric_data)}
    except _ERRORS as error:
        return {"status": "UNAVAILABLE", "reason": _reason(error)}


def observer_health_metric(merchant_id: str, mode: str, state: str,
                           latency_ms: Optional[float] = None,
                           poll_interval: Optional[int] = None) -> list[dict]:
    """Build a standard set of observer health metrics for one connector."""
    now_ts = time.time()
    base_dims = [{"Name": "MerchantId", "Value": merchant_id},
                 {"Name": "ConnectorMode", "Value": mode}]
    metrics = [
        {
            "MetricName": "ConnectorState",
            "Dimensions": base_dims,
            "Value": 1.0,
            "Unit": "Count",
            "Timestamp": now_ts,
        },
        {
            "MetricName": "ConnectorStateValue",
            "Dimensions": base_dims + [{"Name": "State", "Value": state}],
            "Value": 1.0,
            "Unit": "Count",
            "Timestamp": now_ts,
        },
    ]
    if latency_ms is not None:
        metrics.append({
            "MetricName": "PollLatencyMs",
            "Dimensions": base_dims,
            "Value": float(latency_ms),
            "Unit": "Milliseconds",
            "Timestamp": now_ts,
        })
    if poll_interval is not None:
        metrics.append({
            "MetricName": "PollIntervalSeconds",
            "Dimensions": base_dims,
            "Value": float(poll_interval),
            "Unit": "Seconds",
            "Timestamp": now_ts,
        })
    return metrics


"""CPU report: average CPUUtilization per running instance from CloudWatch."""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from awstools import aws
from awstools.tags import tag_value

log = logging.getLogger(__name__)

CPU_HIGH = 80.0  # above this: maybe scale up
CPU_LOW = 5.0  # below this: maybe downsize and save money


def classify(cpu: float | None) -> str:
    if cpu is None:
        return "no-data"
    if cpu > CPU_HIGH:
        return "over-utilised"
    if cpu < CPU_LOW:
        return "under-utilised"
    return "normal"


def average_cpu(region: str, instance_id: str, hours: int = 1) -> float | None:
    cw = aws.cloudwatch(region)
    end = dt.datetime.now(dt.UTC)
    resp = cw.get_metric_statistics(
        Namespace="AWS/EC2",
        MetricName="CPUUtilization",
        Dimensions=[{"Name": "InstanceId", "Value": instance_id}],
        StartTime=end - dt.timedelta(hours=hours),
        EndTime=end,
        Period=300,  # basic monitoring publishes every 5 minutes
        Statistics=["Average"],
    )
    points = [p["Average"] for p in resp.get("Datapoints", []) if "Average" in p]
    if not points:
        return None  # new instance, or nothing published yet
    return round(sum(points) / len(points), 2)


def cpu_report(region: str, hours: int = 1, owner: str | None = None) -> list[dict[str, str]]:
    client = aws.ec2(region)
    filters: list[Any] = [{"Name": "instance-state-name", "Values": ["running"]}]
    if owner:
        filters.append({"Name": "tag:Owner", "Values": [owner]})
    rows: list[dict[str, str]] = []
    for page in client.get_paginator("describe_instances").paginate(Filters=filters):
        for r in page["Reservations"]:
            for inst in r["Instances"]:
                cpu = average_cpu(region, inst["InstanceId"], hours)
                rows.append(
                    {
                        "name": tag_value(inst.get("Tags"), "Name", inst["InstanceId"]),
                        "id": inst["InstanceId"],
                        "type": inst["InstanceType"],
                        "cpu": f"{cpu}%" if cpu is not None else "n/a",
                        "status": classify(cpu),
                    }
                )
    log.info("cpu report: %d running instance(s)", len(rows))
    return rows

"""Stale instances: stopped longer than N days. They still bill for their EBS disks."""

from __future__ import annotations

import datetime as dt
import logging
import re
from typing import Any

from awstools import aws
from awstools.tags import tag_value

log = logging.getLogger(__name__)

# AWS writes the stop time here, e.g. "User initiated (2026-12-09 05:00:00 GMT)".
# moto (our test fake) writes UTC instead of GMT, so accept both.
_STOP_RE = re.compile(r"\((\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (?:GMT|UTC)\)")


def stopped_at(reason: str) -> dt.datetime | None:
    m = _STOP_RE.search(reason or "")
    if not m:
        return None
    return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.UTC)


def find_stale(region: str, days: int, owner: str | None = None) -> list[dict[str, str]]:
    client = aws.ec2(region)
    cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(days=days)
    filters: list[Any] = [{"Name": "instance-state-name", "Values": ["stopped"]}]
    if owner:
        filters.append({"Name": "tag:Owner", "Values": [owner]})

    rows: list[dict[str, str]] = []
    for page in client.get_paginator("describe_instances").paginate(Filters=filters):
        for r in page["Reservations"]:
            for inst in r["Instances"]:
                when = stopped_at(inst.get("StateTransitionReason", ""))
                if when is None:
                    # default safe: we can't tell how long, so we report and skip
                    log.warning("skip %s: no stop time found", inst["InstanceId"])
                    continue
                if when <= cutoff:
                    rows.append(
                        {
                            "id": inst["InstanceId"],
                            "name": tag_value(inst.get("Tags"), "Name", "-"),
                            "stopped": when.strftime("%Y-%m-%d %H:%M"),
                            "owner": tag_value(inst.get("Tags"), "Owner"),
                        }
                    )
    log.info("%d instance(s) stopped for %d+ day(s)", len(rows), days)
    return rows


def terminate(region: str, ids: list[str]) -> None:
    if ids:
        aws.ec2(region).terminate_instances(InstanceIds=ids)
        log.info("terminate requested for %s", ", ".join(ids))

"""EC2 inventory: every instance in a region, with missing tags flagged."""

from __future__ import annotations

import logging
from typing import Any

from awstools import aws
from awstools.tags import missing_tags, tag_value

log = logging.getLogger(__name__)


def get_inventory(region: str, owner: str | None = None) -> list[dict[str, str]]:
    client = aws.ec2(region)
    filters: list[Any] = [
        # terminated instances linger for about an hour; they are not inventory
        {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}
    ]
    if owner:
        filters.append({"Name": "tag:Owner", "Values": [owner]})

    rows: list[dict[str, str]] = []
    for page in client.get_paginator("describe_instances").paginate(Filters=filters):
        for reservation in page["Reservations"]:
            for inst in reservation["Instances"]:
                tags = inst.get("Tags", [])
                missing = missing_tags(tags)
                rows.append(
                    {
                        "id": inst["InstanceId"],
                        "name": tag_value(tags, "Name", "-"),
                        "state": inst["State"]["Name"],
                        "type": inst["InstanceType"],
                        "owner": tag_value(tags, "Owner"),
                        "launched": inst["LaunchTime"].strftime("%Y-%m-%d"),
                        "missing": ", ".join(missing) if missing else "none",
                    }
                )
    log.info("found %d instance(s) in %s", len(rows), region)
    return rows

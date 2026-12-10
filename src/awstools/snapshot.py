"""EBS snapshots: create for volumes tagged Backup=true, prune old ones we made."""

from __future__ import annotations

import datetime as dt
import logging
from typing import TYPE_CHECKING

from awstools import aws

if TYPE_CHECKING:
    from mypy_boto3_ec2 import EC2Client

log = logging.getLogger(__name__)


def _today() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%d")


def _already_snapshotted_today(client: EC2Client, volume_id: str) -> bool:
    """Idempotency: if we already made today's snapshot, do not make another."""
    resp = client.describe_snapshots(
        OwnerIds=["self"],
        Filters=[
            {"Name": "tag:AutomatedBy", "Values": ["awstools"]},
            {"Name": "tag:SourceVolume", "Values": [volume_id]},
            {"Name": "tag:Date", "Values": [_today()]},
        ],
    )
    return len(resp["Snapshots"]) > 0


def snapshot_volumes(
    region: str,
    tag_key: str = "Backup",
    tag_value: str = "true",
    dry_run: bool = False,
) -> list[str]:
    """Snapshot every volume tagged tag_key=tag_value. Returns new snapshot IDs."""
    client = aws.ec2(region)
    snap_ids: list[str] = []
    pages = client.get_paginator("describe_volumes").paginate(
        Filters=[{"Name": f"tag:{tag_key}", "Values": [tag_value]}]
    )
    for page in pages:
        for vol in page["Volumes"]:
            vid = vol["VolumeId"]
            if _already_snapshotted_today(client, vid):
                log.info("skip %s: already has a snapshot from today", vid)
                continue
            if dry_run:  # guard BEFORE the call that changes anything
                log.info("[dry-run] would snapshot %s", vid)
                continue
            resp = client.create_snapshot(
                VolumeId=vid,
                Description=f"awstools snapshot of {vid} on {_today()}",
                TagSpecifications=[
                    {
                        "ResourceType": "snapshot",
                        "Tags": [
                            {"Key": "AutomatedBy", "Value": "awstools"},
                            {"Key": "SourceVolume", "Value": vid},
                            {"Key": "Date", "Value": _today()},
                            {"Key": "Project", "Value": "stackforge-automation"},
                        ],
                    }
                ],
            )
            snap_ids.append(resp["SnapshotId"])
            log.info("snapshotted %s -> %s", vid, resp["SnapshotId"])
    return snap_ids


def prune_old_snapshots(region: str, older_than_days: int, dry_run: bool = True) -> list[str]:
    """Delete snapshots tagged AutomatedBy=awstools older than N days.

    Only touches snapshots this tool created. Dry-run unless told otherwise.
    """
    client = aws.ec2(region)
    cutoff = dt.datetime.now(dt.UTC) - dt.timedelta(days=older_than_days)

    # Collect first, delete after, so we never change a list while paging it.
    to_delete: list[tuple[str, dt.datetime]] = []
    pages = client.get_paginator("describe_snapshots").paginate(
        OwnerIds=["self"],
        Filters=[{"Name": "tag:AutomatedBy", "Values": ["awstools"]}],
    )
    for page in pages:
        for snap in page["Snapshots"]:
            if snap["StartTime"] <= cutoff:
                to_delete.append((snap["SnapshotId"], snap["StartTime"]))

    deleted: list[str] = []
    for sid, started in to_delete:
        if dry_run:
            log.info("[dry-run] would delete %s (created %s)", sid, started.isoformat())
            continue
        client.delete_snapshot(SnapshotId=sid)
        deleted.append(sid)
        log.info("deleted %s", sid)
    if not to_delete:
        log.info("nothing older than %d day(s) to prune", older_than_days)
    return deleted

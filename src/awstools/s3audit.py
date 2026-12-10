"""S3 audit: flag buckets without full public-access block or without versioning."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from awstools import aws

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client

log = logging.getLogger(__name__)


@dataclass
class BucketResult:
    name: str
    public_blocked: bool
    versioning: bool
    issues: list[str] = field(default_factory=list)

    @property
    def compliant(self) -> bool:
        return not self.issues


def public_access_blocked(client: S3Client, bucket: str) -> bool:
    try:
        cfg = client.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchPublicAccessBlockConfiguration":
            return False  # no block at bucket level: treat as not safe
        raise
    return all(
        cfg.get(k, False)
        for k in (
            "BlockPublicAcls",
            "IgnorePublicAcls",
            "BlockPublicPolicy",
            "RestrictPublicBuckets",
        )
    )


def versioning_enabled(client: S3Client, bucket: str) -> bool:
    # A bucket that never had versioning returns no "Status" key at all.
    return client.get_bucket_versioning(Bucket=bucket).get("Status") == "Enabled"


def audit_buckets(prefix: str | None = None) -> list[BucketResult]:
    client = aws.s3()
    results: list[BucketResult] = []
    names = [
        b["Name"]
        for page in client.get_paginator("list_buckets").paginate()
        for b in page.get("Buckets", [])
    ]
    for name in names:
        if prefix and not name.startswith(prefix):
            continue
        blocked = public_access_blocked(client, name)
        versioned = versioning_enabled(client, name)
        r = BucketResult(name, blocked, versioned)
        if not blocked:
            r.issues.append("public access not fully blocked")
        if not versioned:
            r.issues.append("versioning disabled")
        results.append(r)
        log.info("checked %s: %s", name, "ok" if r.compliant else ", ".join(r.issues))
    return results

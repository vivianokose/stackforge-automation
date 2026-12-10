"""One place to build boto3 clients, so every command gets the same retries."""

from __future__ import annotations

from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

if TYPE_CHECKING:
    from mypy_boto3_cloudwatch import CloudWatchClient
    from mypy_boto3_ec2 import EC2Client
    from mypy_boto3_s3 import S3Client

# botocore retries throttling and network errors for us, with backoff.
DEFAULT_CONFIG = Config(
    retries={"max_attempts": 10, "mode": "adaptive"},
    user_agent_extra="awstools/0.1.0",
)


def _session(region: str | None, profile: str | None) -> boto3.Session:
    # region=None falls back to AWS_DEFAULT_REGION or ~/.aws/config
    return boto3.Session(profile_name=profile, region_name=region)


def ec2(region: str | None = None, profile: str | None = None) -> EC2Client:
    return _session(region, profile).client("ec2", config=DEFAULT_CONFIG)


def s3(region: str | None = None, profile: str | None = None) -> S3Client:
    return _session(region, profile).client("s3", config=DEFAULT_CONFIG)


def cloudwatch(region: str | None = None, profile: str | None = None) -> CloudWatchClient:
    return _session(region, profile).client("cloudwatch", config=DEFAULT_CONFIG)

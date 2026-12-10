import os

import boto3
import pytest
from moto import mock_aws

REGION = "us-east-1"


@pytest.fixture(autouse=True)
def fake_creds(monkeypatch: pytest.MonkeyPatch) -> None:
    # Never let tests touch a real account.
    for k in ("AWS_PROFILE", "SLACK_WEBHOOK_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)


@pytest.fixture
def aws():
    with mock_aws():
        yield


@pytest.fixture
def ec2(aws):
    return boto3.client("ec2", region_name=REGION)


def make_volume(ec2, backup: bool) -> str:
    kwargs = {"AvailabilityZone": f"{REGION}a", "Size": 1}
    if backup:
        kwargs["TagSpecifications"] = [
            {"ResourceType": "volume", "Tags": [{"Key": "Backup", "Value": "true"}]}
        ]
    return ec2.create_volume(**kwargs)["VolumeId"]


def make_instance(ec2, tags: dict[str, str] | None = None) -> str:
    ami = ec2.describe_images(Owners=["amazon"])["Images"][0]["ImageId"]
    kwargs = {"ImageId": ami, "MinCount": 1, "MaxCount": 1, "InstanceType": "t3.micro"}
    if tags:
        kwargs["TagSpecifications"] = [
            {"ResourceType": "instance", "Tags": [{"Key": k, "Value": v} for k, v in tags.items()]}
        ]
    return ec2.run_instances(**kwargs)["Instances"][0]["InstanceId"]


os.environ.setdefault("AWS_DEFAULT_REGION", REGION)

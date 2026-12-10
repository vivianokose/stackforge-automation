import boto3
import pytest
import requests
from conftest import REGION

from awstools import uptime
from awstools.s3audit import audit_buckets


def test_s3_audit(aws):
    s3 = boto3.client("s3", region_name=REGION)
    s3.create_bucket(Bucket="m14-good")
    s3.put_bucket_versioning(Bucket="m14-good", VersioningConfiguration={"Status": "Enabled"})
    s3.put_public_access_block(
        Bucket="m14-good",
        PublicAccessBlockConfiguration={
            k: True
            for k in (
                "BlockPublicAcls",
                "IgnorePublicAcls",
                "BlockPublicPolicy",
                "RestrictPublicBuckets",
            )
        },
    )
    s3.create_bucket(Bucket="m14-bad")
    s3.create_bucket(Bucket="other-team")
    res = {r.name: r for r in audit_buckets(prefix="m14-")}
    assert set(res) == {"m14-good", "m14-bad"}
    assert res["m14-good"].compliant
    assert res["m14-bad"].issues == ["public access not fully blocked", "versioning disabled"]


class FakeResp:
    def __init__(self, code: int) -> None:
        self.status_code = code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


def test_check_urls(monkeypatch):
    def fake_get(url, timeout):
        if "down" in url:
            raise requests.ConnectionError("refused")
        return FakeResp(200)

    monkeypatch.setattr(uptime.requests, "get", fake_get)
    up, down = uptime.check_urls(["https://up.example", "https://down.example"])
    assert up.ok and up.status == 200
    assert not down.ok and down.status == 0


def test_slack_failure_is_loud(monkeypatch):
    monkeypatch.setattr(uptime.requests, "post", lambda *a, **k: FakeResp(404))
    with pytest.raises(requests.HTTPError):
        uptime.post_to_slack("https://hooks.slack.example/x", "hi")


def test_emit_metrics(aws):
    uptime.emit_metrics([uptime.Check("https://a.example", 200, 12.0)], REGION)
    cw = boto3.client("cloudwatch", region_name=REGION)
    names = {m["MetricName"] for m in cw.list_metrics(Namespace="awstools/uptime")["Metrics"]}
    assert names == {"Up"}

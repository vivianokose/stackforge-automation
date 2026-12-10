from conftest import make_instance, make_volume
from typer.testing import CliRunner

from awstools import uptime
from awstools.cli import app

runner = CliRunner()


def test_help():
    r = runner.invoke(app, ["--help"])
    assert r.exit_code == 0
    for cmd in ("inventory", "snapshot", "prune", "s3-audit", "cpu", "uptime", "stale"):
        assert cmd in r.output


def test_snapshot_then_prune_flow(ec2):
    make_volume(ec2, backup=True)
    assert "dry-run" in runner.invoke(app, ["snapshot", "--dry-run"]).output
    assert "created 1" in runner.invoke(app, ["snapshot"]).output
    assert "no new snapshots" in runner.invoke(app, ["snapshot"]).output
    assert "nothing deleted" in runner.invoke(app, ["prune", "--older-than-days", "0"]).output
    assert "deleted 1" in runner.invoke(app, ["prune", "--older-than-days", "0", "--apply"]).output


def test_inventory_and_cpu(ec2):
    make_instance(ec2, {"Name": "naked"})
    r = runner.invoke(app, ["inventory"])
    assert r.exit_code == 0 and "missing required tags" in r.output
    assert runner.invoke(app, ["cpu"]).exit_code == 0


def test_s3_audit_exit_code(aws):
    import boto3

    boto3.client("s3").create_bucket(Bucket="m14-bad")
    assert runner.invoke(app, ["s3-audit", "--prefix", "m14-"]).exit_code == 1
    assert runner.invoke(app, ["s3-audit", "--prefix", "nomatch"]).exit_code == 0


def test_uptime_failure_alerts(monkeypatch, aws):
    sent = []
    monkeypatch.setattr(uptime, "check_urls", lambda urls: [uptime.Check(urls[0], 503, 5.0)])
    monkeypatch.setattr(uptime, "post_to_slack", lambda hook, msg: sent.append(msg))
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.example/x")
    r = runner.invoke(app, ["uptime", "https://down.example"])
    assert r.exit_code == 1 and "503" in sent[0]


def test_uptime_ok(monkeypatch, aws):
    monkeypatch.setattr(uptime, "check_urls", lambda urls: [uptime.Check(urls[0], 200, 5.0)])
    assert runner.invoke(app, ["uptime", "https://up.example", "--no-metrics"]).exit_code == 0


def test_stale_apply_with_yes(ec2):
    iid = make_instance(ec2, {"Owner": "vivian"})
    ec2.stop_instances(InstanceIds=[iid])
    r = runner.invoke(app, ["stale", "--days", "0", "--apply", "--yes"])
    assert r.exit_code == 0 and iid in r.output

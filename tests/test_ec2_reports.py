from conftest import REGION, make_instance

from awstools.cpu import classify, cpu_report
from awstools.inventory import get_inventory
from awstools.stale import find_stale, stopped_at, terminate
from awstools.tags import missing_tags, tag_value

FULL = {"Name": "web", "Environment": "lab", "Project": "m14", "Owner": "vivian"}


def test_tag_helpers():
    tags = [{"Key": "Name", "Value": "web"}]
    assert tag_value(tags, "Name") == "web"
    assert tag_value(None, "Name") == "MISSING"
    assert missing_tags(tags) == ["Environment", "Owner", "Project"]
    assert missing_tags([{"Key": k, "Value": v} for k, v in FULL.items()]) == []


def test_inventory_flags_missing_tags(ec2):
    make_instance(ec2, FULL)
    make_instance(ec2, {"Name": "naked"})
    rows = {r["name"]: r for r in get_inventory(REGION)}
    assert rows["web"]["missing"] == "none"
    assert rows["naked"]["missing"] == "Environment, Owner, Project"


def test_inventory_owner_filter(ec2):
    make_instance(ec2, FULL)
    make_instance(ec2, {"Owner": "someone-else"})
    assert [r["owner"] for r in get_inventory(REGION, owner="vivian")] == ["vivian"]


def test_classify():
    assert classify(None) == "no-data"
    assert classify(95) == "over-utilised"
    assert classify(1) == "under-utilised"
    assert classify(40) == "normal"


def test_cpu_report_new_instance_has_no_data(ec2):
    make_instance(ec2, FULL)
    rows = cpu_report(REGION)
    assert rows[0]["status"] == "no-data" and rows[0]["cpu"] == "n/a"


def test_stopped_at_parses_aws_and_moto_formats():
    assert stopped_at("User initiated (2026-12-01 10:00:00 GMT)").day == 1
    assert stopped_at("User initiated (2026-12-01 10:00:00 UTC)") is not None
    assert stopped_at("") is None


def test_find_stale_and_terminate(ec2):
    iid = make_instance(ec2, FULL)
    ec2.stop_instances(InstanceIds=[iid])
    assert find_stale(REGION, days=1) == []  # stopped just now
    rows = find_stale(REGION, days=0, owner="vivian")
    assert [r["id"] for r in rows] == [iid]
    terminate(REGION, [iid])
    state = ec2.describe_instances(InstanceIds=[iid])["Reservations"][0]["Instances"][0]["State"]
    assert state["Name"] in ("shutting-down", "terminated")

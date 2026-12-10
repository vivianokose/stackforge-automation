from conftest import REGION, make_volume

from awstools.snapshot import prune_old_snapshots, snapshot_volumes


def _awstools_snaps(ec2):
    return ec2.describe_snapshots(
        OwnerIds=["self"], Filters=[{"Name": "tag:AutomatedBy", "Values": ["awstools"]}]
    )["Snapshots"]


def test_snapshots_only_tagged_volumes(ec2):
    tagged = make_volume(ec2, backup=True)
    untagged = make_volume(ec2, backup=False)
    ids = snapshot_volumes(REGION)
    assert len(ids) == 1
    vols = {s["VolumeId"] for s in _awstools_snaps(ec2)}
    assert tagged in vols and untagged not in vols


def test_dry_run_creates_nothing(ec2):
    make_volume(ec2, backup=True)
    assert snapshot_volumes(REGION, dry_run=True) == []
    assert _awstools_snaps(ec2) == []


def test_second_run_same_day_is_skipped(ec2):
    make_volume(ec2, backup=True)
    assert len(snapshot_volumes(REGION)) == 1
    assert snapshot_volumes(REGION) == []  # idempotent
    assert len(_awstools_snaps(ec2)) == 1


def test_prune_dry_run_keeps_everything(ec2):
    make_volume(ec2, backup=True)
    snapshot_volumes(REGION)
    assert prune_old_snapshots(REGION, older_than_days=0, dry_run=True) == []
    assert len(_awstools_snaps(ec2)) == 1


def test_prune_apply_deletes_only_our_snapshots(ec2):
    vid = make_volume(ec2, backup=True)
    snapshot_volumes(REGION)
    manual = ec2.create_snapshot(VolumeId=vid)["SnapshotId"]  # not ours
    deleted = prune_old_snapshots(REGION, older_than_days=0, dry_run=False)
    assert len(deleted) == 1
    left = {s["SnapshotId"] for s in ec2.describe_snapshots(OwnerIds=["self"])["Snapshots"]}
    assert manual in left


def test_prune_keeps_recent(ec2):
    make_volume(ec2, backup=True)
    snapshot_volumes(REGION)
    assert prune_old_snapshots(REGION, older_than_days=30, dry_run=False) == []

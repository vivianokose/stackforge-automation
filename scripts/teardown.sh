#!/usr/bin/env bash
export AWS_PAGER=""
# Module 14 teardown. Written BEFORE launch.sh, run at the end of every session.
# Removes: the m14 test instance, every awstools snapshot, the m14 test buckets.
set -euo pipefail

REGION="${AWS_DEFAULT_REGION:-us-east-1}"
TAG_PROJECT="m14-automation"
BUCKET_PREFIX="${BUCKET_PREFIX:-m14-vivian}"

echo "== 1/4 terminate m14 instances"
# xargs joins multi-line output into one line, so read gets every ID
read -r -a ids <<< "$(aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Project,Values=$TAG_PROJECT" \
            "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'Reservations[].Instances[].InstanceId' --output text | xargs)"
if [ "${#ids[@]}" -gt 0 ]; then
  aws ec2 terminate-instances --region "$REGION" --instance-ids "${ids[@]}" >/dev/null
  echo "terminating: ${ids[*]} (waiting...)"
  aws ec2 wait instance-terminated --region "$REGION" --instance-ids "${ids[@]}"
else
  echo "none running"
fi

echo "== 2/4 delete awstools snapshots"
read -r -a snaps <<< "$(aws ec2 describe-snapshots --region "$REGION" --owner-ids self \
  --filters "Name=tag:AutomatedBy,Values=awstools" \
  --query 'Snapshots[].SnapshotId' --output text | xargs)"
if [ "${#snaps[@]}" -gt 0 ]; then
  # a snapshot still "pending" can't always be deleted yet, so wait for it
  echo "waiting for snapshots to complete: ${snaps[*]}"
  aws ec2 wait snapshot-completed --region "$REGION" --snapshot-ids "${snaps[@]}"
fi
for s in "${snaps[@]}"; do
  aws ec2 delete-snapshot --region "$REGION" --snapshot-id "$s" && echo "deleted $s"
done
if [ "${#snaps[@]}" -eq 0 ]; then echo "none found"; fi

echo "== 3/4 delete m14 test buckets (all versions)"
for b in $(aws s3api list-buckets --query "Buckets[?starts_with(Name, '$BUCKET_PREFIX')].Name" --output text); do
  # versioned buckets keep old versions; 'rb --force' alone can fail on them
  aws s3api delete-objects --bucket "$b" --delete "$(aws s3api list-object-versions --bucket "$b" \
    --query '{Objects: Versions[].{Key:Key,VersionId:VersionId}}' --output json)" >/dev/null 2>&1 || true
  aws s3api delete-objects --bucket "$b" --delete "$(aws s3api list-object-versions --bucket "$b" \
    --query '{Objects: DeleteMarkers[].{Key:Key,VersionId:VersionId}}' --output json)" >/dev/null 2>&1 || true
  aws s3 rb "s3://$b" --force && echo "deleted bucket $b"
done

echo "== 4/4 verify (every line below should be empty or 0)"
echo -n "instances: "; aws ec2 describe-instances --region "$REGION" \
  --filters "Name=tag:Project,Values=$TAG_PROJECT" "Name=instance-state-name,Values=pending,running,stopping,stopped" \
  --query 'length(Reservations[].Instances[])' --output text
echo -n "volumes:   "; aws ec2 describe-volumes --region "$REGION" \
  --filters "Name=tag:Project,Values=$TAG_PROJECT" --query 'length(Volumes)' --output text
echo -n "snapshots: "; aws ec2 describe-snapshots --region "$REGION" --owner-ids self \
  --filters "Name=tag:AutomatedBy,Values=awstools" --query 'length(Snapshots)' --output text
echo -n "buckets:   "; aws s3api list-buckets \
  --query "length(Buckets[?starts_with(Name, '$BUCKET_PREFIX')])" --output text
echo "Also: crontab -l should show no awstools line."

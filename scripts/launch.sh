#!/usr/bin/env bash
export AWS_PAGER=""
# Module 14 test resources: one t3.micro (volume tagged Backup=true) and two buckets.
# Run scripts/teardown.sh at the end of the session.
set -euo pipefail

REGION="${AWS_DEFAULT_REGION:-us-east-1}"
SUFFIX="$(date +%Y%m%d)"
BUCKET_PREFIX="${BUCKET_PREFIX:-m14-vivian}"
TAGS="{Key=Project,Value=m14-automation},{Key=Owner,Value=vivian},{Key=Environment,Value=lab},{Key=Module,Value=14}"

AMI=$(aws ssm get-parameter --region "$REGION" \
  --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
  --query 'Parameter.Value' --output text)
echo "AMI: $AMI"

# No key pair, no SSH: we never log in. IMDSv2 required.
aws ec2 run-instances --region "$REGION" \
  --image-id "$AMI" --instance-type t3.micro --count 1 \
  --metadata-options "HttpTokens=required" \
  --tag-specifications \
    "ResourceType=instance,Tags=[{Key=Name,Value=m14-sentinel},$TAGS]" \
    "ResourceType=volume,Tags=[{Key=Name,Value=m14-sentinel-root},{Key=Backup,Value=true},$TAGS]" \
  --query 'Instances[0].InstanceId' --output text

# Bucket 1: versioning ON (should pass the audit)
aws s3api create-bucket --bucket "$BUCKET_PREFIX-good-$SUFFIX" --region "$REGION" >/dev/null
aws s3api put-bucket-versioning --bucket "$BUCKET_PREFIX-good-$SUFFIX" \
  --versioning-configuration Status=Enabled
# Bucket 2: versioning OFF (should fail the audit)
aws s3api create-bucket --bucket "$BUCKET_PREFIX-bad-$SUFFIX" --region "$REGION" >/dev/null
for b in "$BUCKET_PREFIX-good-$SUFFIX" "$BUCKET_PREFIX-bad-$SUFFIX"; do
  # New buckets get this by default since 2023; set it anyway so the result is certain.
  aws s3api put-public-access-block --bucket "$b" --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"
  aws s3api put-bucket-tagging --bucket "$b" \
    --tagging "TagSet=[{Key=Project,Value=m14-automation},{Key=Owner,Value=vivian},{Key=Environment,Value=lab},{Key=Module,Value=14}]"
done
echo "buckets: $BUCKET_PREFIX-good-$SUFFIX $BUCKET_PREFIX-bad-$SUFFIX"

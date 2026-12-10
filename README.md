# awstools

![ci](https://github.com/vivianokose/stackforge-automation/actions/workflows/ci.yml/badge.svg)

Safe AWS automation for StackForge, written in Python with boto3.
Read-only commands run freely. Anything that deletes needs `--apply`.

| Command | What it does | Changes AWS? |
|---|---|---|
| `inventory` | Lists EC2 instances, flags missing `Environment`, `Project`, `Owner` tags | no |
| `snapshot` | Snapshots every EBS volume tagged `Backup=true`, once per volume per day | creates snapshots |
| `prune` | Deletes snapshots tagged `AutomatedBy=awstools` older than N days | only with `--apply` |
| `s3-audit` | Checks buckets for full public-access block and versioning, exits 1 on a violation | no |
| `cpu` | Average CPU per running instance from CloudWatch, flagged high or low | no |
| `uptime` | Checks URLs, sends `Up` 1 or 0 to CloudWatch, alerts Slack on failure, exits 1 | 1 custom metric per URL |
| `stale` | Lists instances stopped for N+ days | terminates only with `--apply` |

Part of my DevOps training. Module write-up, screenshots and runbook:
[nexaops-operations-lab/14-automation](https://github.com/vivianokose/nexaops-operations-lab/tree/main/14-automation).

## Install

```bash
uv sync                      # for development
uv tool install .            # puts `awstools` on your PATH (for cron)
```

Credentials come from the normal AWS chain (`aws configure`, env vars, or an instance role). Nothing is hardcoded.

## Use

```bash
awstools inventory --owner vivian
awstools snapshot --dry-run
awstools snapshot
awstools prune --older-than-days 30            # dry-run
awstools prune --older-than-days 30 --apply    # deletes
awstools s3-audit --prefix m14-vivian
awstools cpu --hours 1
SLACK_WEBHOOK_URL=... awstools uptime https://viviancloud.site
awstools stale --days 7
```

## Design rules

- **Dry-run first.** Destructive commands do nothing without `--apply`.
- **Only touch what we made.** `prune` filters on `AutomatedBy=awstools` and our own account.
- **Idempotent.** A second `snapshot` on the same day skips volumes already done.
- **Default safe.** If `stale` can't tell when an instance stopped, it logs and skips it.
- **Exit codes mean something.** `s3-audit` and `uptime` exit 1 so cron or CI can react.
- **Every list call paginates.** No silent cut-off at page one.
- **Retries in one place.** `aws.py` builds every client with adaptive retries.

## boto3 client vs resource

A **client** maps one-to-one to the AWS API and returns plain dicts. It covers every service and is the one AWS keeps adding features to.
A **resource** wraps those dicts in objects (`ec2.Instance(id).stop()`), which reads nicely, but the boto3 team has said it won't add new features to resources.
This tool uses clients only.

## Test

```bash
uv run pytest           # moto fakes AWS, so tests never touch a real account
uv run ruff check . && uv run mypy
```

## Session scripts

- `scripts/launch.sh`: one t3.micro (volume tagged `Backup=true`) and two test buckets
- `scripts/teardown.sh`: removes all of it, then checks that nothing is left
- `scripts/cron-run.sh`: cron wrapper that sets PATH and loads secrets from `~/.config/awstools/env`

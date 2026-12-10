#!/usr/bin/env bash
# Cron wrapper: cron starts with an almost empty environment, so set it up here.
set -euo pipefail
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
export AWS_DEFAULT_REGION="${AWS_DEFAULT_REGION:-us-east-1}"

# Secrets live outside the repo, readable only by you (chmod 600).
ENV_FILE="$HOME/.config/awstools/env"
# shellcheck source=/dev/null
if [ -f "$ENV_FILE" ]; then set -a; . "$ENV_FILE"; set +a; fi

echo "=== $(date -u +%FT%TZ) awstools $* ==="
exec awstools "$@"

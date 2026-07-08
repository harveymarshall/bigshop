#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
AGENTCORE_DIR="$ROOT_DIR/agentcore"
AGENTCORE_BIN="${AGENTCORE_BIN:-/opt/homebrew/bin/agentcore}"

AGENT_NAME="${AGENT_NAME:-bigshop-agent}"
AWS_REGION="${AWS_REGION:-us-east-1}"
BEDROCK_MODEL_ID="${BEDROCK_MODEL_ID:-google.gemma-4-31b}"
ENABLE_AGENTCORE_BROWSER="${ENABLE_AGENTCORE_BROWSER:-false}"
REQUIRE_BEDROCK="${REQUIRE_BEDROCK:-true}"
AWS_ACCOUNT_ID="${AWS_ACCOUNT_ID:-}"

if [[ ! -x "$AGENTCORE_BIN" ]]; then
  if command -v agentcore >/dev/null 2>&1; then
    AGENTCORE_BIN="$(command -v agentcore)"
  else
    echo "The AgentCore CLI is not installed. Install it with: npm install -g @aws/agentcore" >&2
    exit 1
  fi
fi

if ! "$AGENTCORE_BIN" --version >/dev/null 2>&1; then
  echo "The resolved agentcore binary is not the official npm CLI: $AGENTCORE_BIN" >&2
  exit 1
fi

if [[ -z "${AWS_PROFILE:-}" ]]; then
  echo "Set AWS_PROFILE to your IAM profile, for example: export AWS_PROFILE=default" >&2
  exit 1
fi

if [[ ! -d "$AGENTCORE_DIR" ]]; then
  echo "No agentcore/ project found. Initialize this repo with the AgentCore CLI first." >&2
  exit 1
fi

if [[ -z "$AWS_ACCOUNT_ID" ]]; then
  AWS_ACCOUNT_ID="$(aws sts get-caller-identity --profile "$AWS_PROFILE" --query 'Account' --output text)"
fi

echo "Exporting backend requirements..."
cd "$BACKEND_DIR"
uv export --format requirements-txt --no-hashes --no-dev -o requirements.txt

echo "Ensuring agentcore/aws-targets.json points at $AWS_ACCOUNT_ID in $AWS_REGION..."
cat > "$AGENTCORE_DIR/aws-targets.json" <<EOF
[
  {
    "name": "default",
    "description": "Bigshop AgentCore deployment target",
    "account": "$AWS_ACCOUNT_ID",
    "region": "$AWS_REGION"
  }
]
EOF

echo "Deploying to AgentCore with project config..."
cd "$ROOT_DIR"
"$AGENTCORE_BIN" validate --directory "$AGENTCORE_DIR"
"$AGENTCORE_BIN" deploy -y

echo "Deployment complete. Check runtime status with:"
echo "  cd \"$ROOT_DIR\" && $AGENTCORE_BIN status"


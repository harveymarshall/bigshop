#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

REGION="${AWS_REGION:-${CDK_DEFAULT_REGION:-us-east-1}}"
export AWS_REGION="$REGION"
export CDK_DEFAULT_REGION="$REGION"

if ! command -v aws >/dev/null 2>&1; then
  echo "AWS CLI is required. Install: https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html"
  exit 1
fi

if ! aws sts get-caller-identity >/dev/null 2>&1; then
  echo "AWS credentials are not configured."
  echo "Run: aws login"
  echo "Or set AWS_PROFILE / standard AWS credentials, then retry."
  exit 1
fi

npm install
npx cdk bootstrap "aws://$(aws sts get-caller-identity --query Account --output text)/${REGION}"
npx cdk deploy --require-approval never

echo
echo "Fetch your Shortcuts API key with:"
echo "  aws secretsmanager get-secret-value \\"
echo "    --secret-id \"\$(aws cloudformation describe-stacks --stack-name BigshopQuickCapture --query \"Stacks[0].Outputs[?OutputKey=='ApiKeySecretArn'].OutputValue\" --output text)\" \\"
echo "    --query SecretString --output text"
echo
echo "Capture URL:"
aws cloudformation describe-stacks \
  --stack-name BigshopQuickCapture \
  --query "Stacks[0].Outputs[?OutputKey=='CaptureUrl'].OutputValue" \
  --output text

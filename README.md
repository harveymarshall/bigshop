# Bigshop Meal Shop Agent

This project turns a grocery budget, household size, and supermarket choice into:

- a weekly meal plan
- an aggregated shopping list
- a priced cart estimate for Tesco or Sainsbury's

The app uses a React + Vite frontend, a FastAPI backend managed with `uv`, and a sequential LangGraph workflow that can run with Amazon Bedrock and AgentCore when AWS credentials are configured.

## Project structure

```text
bigshop/
├── frontend/       # React + Vite UI
├── backend/        # FastAPI + LangGraph + AgentCore entrypoint
├── quick-capture/  # Lambda + API Gateway notes endpoint (iPhone Shortcuts → S3)
└── vendor/         # grocery tooling such as uk-grocery-cli
```

### Quick capture (iPhone Shortcuts → S3)

Capture grocery ideas or reminders from your phone into a private S3 bucket:

```bash
cd quick-capture
npm install
npm run deploy
```

See [`quick-capture/README.md`](quick-capture/README.md) for the Shortcuts setup and API details.

## Quickstart

### 1. Install dependencies

From the repo root, you can install frontend and backend dependencies in one step with [Task](https://taskfile.dev/):

```bash
task set-up
```

This runs `npm install` in `frontend/`, `uv sync` in `backend/`, and creates `backend/.env` with default local settings if it does not already exist.

Alternatively, install each part manually:

Frontend:

```bash
cd frontend
npm install
```

Backend:

```bash
cd backend
uv sync
```

Grocery CLI:

```bash
cd vendor/uk-grocery-cli
npm install
npx playwright install chromium
```

### 2. Configure local env

If you used `task set-up`, `backend/.env` is already created. Otherwise, create `backend/.env` with:

```bash
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=google.gemma-3-27b-it
ENABLE_AGENTCORE_BROWSER=false
```

If you want the app to fail loudly instead of falling back to demo meals or placeholder cart items, also export:

```bash
export REQUIRE_BEDROCK=true
export REQUIRE_LIVE_GROCERY=true
```

### 3. Authenticate grocery providers

Sainsbury's login:

```bash
cd vendor/uk-grocery-cli
npm run groc -- --provider sainsburys login --email YOUR_EMAIL --password YOUR_PASSWORD
```

Tesco usually requires cookie import rather than direct username/password auth.

### 4. Start the backend

```bash
cd backend
REQUIRE_BEDROCK=true REQUIRE_LIVE_GROCERY=true uv run uvicorn app.main:app --reload --port 8000
```

If `uv run` does not pick up the project correctly in your shell, this direct venv command also works:

```bash
cd backend
REQUIRE_BEDROCK=true REQUIRE_LIVE_GROCERY=true .venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

### 5. Start the frontend

```bash
cd frontend
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

### 6. Open the app

Open the Vite URL shown in the terminal and use `Sainsbury's` for the verified live path.

The UI includes a tooling readiness panel so you can confirm:

- Bedrock-backed backend is reachable
- the grocery CLI is installed
- Sainsbury's authentication is working
- strict live grocery mode is enabled

## AWS configuration

This repo now assumes AWS deployment in `us-east-1` and a default Bedrock model of `google.gemma-3-27b-it`.

To use Bedrock instead of the built-in demo planner, configure either `AWS_PROFILE` or standard AWS credentials and set the region and model:

```bash
export AWS_REGION=us-east-1
export BEDROCK_MODEL_ID=google.gemma-3-27b-it
export AWS_PROFILE=your-profile
```

Without AWS credentials, the backend falls back to a deterministic demo meal plan so the rest of the UI and graph can still be exercised locally.

### Deployment checklist

For AgentCore deployment in `us-east-1`, make sure you have:

- Bedrock model access to `google.gemma-3-27b-it`
- an execution role with Bedrock, AgentCore, and CloudWatch permissions
- optional AgentCore Memory resource if you want persistent sessions

Useful runtime environment variables:

```bash
export AWS_REGION=us-east-1
export BEDROCK_MODEL_ID=google.gemma-3-27b-it
export AGENTCORE_MEMORY_ID=your-memory-id
export ENABLE_AGENTCORE_BROWSER=false
export REQUIRE_BEDROCK=true
export REQUIRE_LIVE_GROCERY=true
```

The deployable AgentCore entrypoint is `backend/agentcore_entry.py`.

### AgentCore CLI deployment

This repo includes a helper script for the CLI workflow:

```bash
export AWS_PROFILE=bigshopagent
export AWS_REGION=us-east-1
export EXECUTION_ROLE_ARN=arn:aws:iam::<account-id>:role/BigshopAgentCoreRuntimeRole

./scripts/deploy_agentcore.sh
```

What the script does:

- exports `backend/requirements.txt` from `uv.lock`
- runs `agentcore configure` against `backend/agentcore_entry.py`
- deploys the runtime with `AWS_REGION=us-east-1`
- sets `REQUIRE_BEDROCK=true` so cloud deployments fail loudly if Bedrock is unavailable instead of silently falling back to demo mode

Supporting IAM files for the runtime role are included at:

- `docs/aws/agentcore-runtime-role-trust-policy.json`
- `docs/aws/agentcore-runtime-role-policy.json`

If you prefer to run the commands manually, the equivalent flow is:

```bash
cd backend
uv export --format requirements-txt --no-hashes -o requirements.txt

cd ..
agentcore configure \
  --entrypoint backend/agentcore_entry.py \
  --name bigshop-agent \
  --region us-east-1 \
  --runtime PYTHON_3_12 \
  --protocol HTTP \
  --deployment-type direct_code_deploy \
  --requirements-file backend/requirements.txt \
  --execution-role "$EXECUTION_ROLE_ARN" \
  --non-interactive

agentcore deploy -y \
  --env AWS_REGION=us-east-1 \
  --env BEDROCK_MODEL_ID=google.gemma-3-27b-it \
  --env ENABLE_AGENTCORE_BROWSER=false \
  --env REQUIRE_BEDROCK=true \
  --env REQUIRE_LIVE_GROCERY=true
```

## Grocery CLI

The project vendors [`uk-grocery-cli`](https://github.com/abracadabra50/uk-grocery-cli) at `vendor/uk-grocery-cli`.

Install its dependencies:

```bash
cd vendor/uk-grocery-cli
npm install
npx playwright install chromium
```

Authentication is required before live product search works:

```bash
cd vendor/uk-grocery-cli
npm run groc -- --provider sainsburys login --email YOUR_EMAIL --password YOUR_PASSWORD
```

Tesco typically requires cookie import rather than direct username/password auth.

## Browser fallback

The grocery search path tries `uk-grocery-cli` first. If it fails and AgentCore Browser is enabled, the backend can attempt browser fallback:

```bash
export ENABLE_AGENTCORE_BROWSER=true
export AWS_REGION=us-east-1
```

## AgentCore entrypoint

The AgentCore deployment entrypoint lives at `backend/agentcore_entry.py`.


# Bigshop Meal Shop Agent

This project turns a grocery budget, household size, and supermarket choice into:

- a weekly meal plan
- an aggregated shopping list
- a priced cart estimate for Tesco or Sainsbury's

The app uses a React + Vite frontend, a FastAPI backend managed with `uv`, and a sequential LangGraph workflow that can run with Amazon Bedrock and AgentCore when AWS credentials are configured.

## Project structure

```text
bigshop/
├── frontend/  # React + Vite UI
├── backend/   # FastAPI + LangGraph + AgentCore entrypoint
└── vendor/    # grocery tooling such as uk-grocery-cli
```

## Local setup

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Backend

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

If `uv run` does not pick up the project correctly in your shell, this direct venv command also works:

```bash
cd backend
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

## AWS configuration

To use Bedrock instead of the built-in demo planner, configure either `AWS_PROFILE` or standard AWS credentials and set a model:

```bash
export AWS_REGION=eu-central-1
export BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20240620-v1:0
export AWS_PROFILE=your-profile
```

Without AWS credentials, the backend falls back to a deterministic demo meal plan so the rest of the UI and graph can still be exercised locally.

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
export AWS_REGION=eu-central-1
```

## AgentCore entrypoint

The AgentCore deployment entrypoint lives at `backend/agentcore_entry.py`.


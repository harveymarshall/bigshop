# Quick Capture Notes

A small serverless endpoint for capturing notes from the **iPhone Shortcuts** app into a private **S3** bucket.

```text
iPhone Shortcuts  --POST /notes-->  API Gateway HTTP API  -->  Lambda  -->  S3
                                         x-api-key
```

## What you get

| Resource | Purpose |
|---|---|
| HTTP API `POST /notes` | Accepts plain text or JSON notes |
| HTTP API `GET /health` | Unauthenticated liveness check |
| Lambda (Node.js 22) | Validates API key and writes the note |
| Secrets Manager secret | Random `x-api-key` for Shortcuts |
| Private S3 bucket | Stores each note as a markdown object |

Typical personal use stays well under **$1/month** (API Gateway + Lambda + S3 free-tier friendly).

## Deploy

Prerequisites:

- AWS credentials (`aws login`, `AWS_PROFILE`, or standard env vars)
- AWS CLI v2
- Node.js 20+

```bash
cd quick-capture
npm install
npm test
npm run deploy
```

The deploy script bootstraps CDK in `us-east-1` by default (override with `AWS_REGION`) and prints:

- `CaptureUrl` — the Shortcuts POST URL
- how to fetch the API key from Secrets Manager

Manual deploy:

```bash
npx cdk bootstrap
npx cdk deploy
```

Fetch the API key after deploy:

```bash
SECRET_ARN=$(aws cloudformation describe-stacks \
  --stack-name BigshopQuickCapture \
  --query "Stacks[0].Outputs[?OutputKey=='ApiKeySecretArn'].OutputValue" \
  --output text)

aws secretsmanager get-secret-value \
  --secret-id "$SECRET_ARN" \
  --query SecretString \
  --output text
```

## Request formats

### Plain text (simplest for Shortcuts)

```http
POST /notes
x-api-key: <secret>
content-type: text/plain

Buy coriander and wrap bread
```

### JSON

```http
POST /notes
x-api-key: <secret>
content-type: application/json

{
  "text": "Try a pasta night with mushrooms",
  "title": "Meal idea",
  "tags": ["meals", "dinner"]
}
```

Accepted JSON text fields: `text`, `note`, or `content`.

### Success response

```json
{
  "ok": true,
  "id": "…",
  "bucket": "bigshopquickcapture-notesbucket-…",
  "key": "notes/2026/07/25/143005-meal-idea-a1b2c3d4.md",
  "createdAt": "2026-07-25T14:30:05.000Z"
}
```

Notes are stored as markdown with YAML front matter under `notes/YYYY/MM/DD/`.

## iPhone Shortcuts setup

1. Open **Shortcuts** → **+** → name it **Capture Note**.
2. Add **Ask for Input**
   - Input type: Text
   - Prompt: `Quick note`
3. Add **Get Contents of URL**
   - URL: the `CaptureUrl` stack output
   - Method: `POST`
   - Headers:
     - `x-api-key` = your Secrets Manager value
     - `content-type` = `text/plain`
   - Request Body: **File** → choose the Ask for Input variable  
     (or **Request Body: Text** with the same variable if your iOS version shows that)
4. Optional: add **Show Notification** with `Saved` on success.
5. Add the shortcut to the Home Screen or Lock Screen for one-tap capture.

### Dictation-friendly variant

1. **Ask for Input** with *Dictate text* enabled, or start from **Dictate Text**.
2. POST the dictated text to `/notes` as above.

### JSON variant with a title

Set `content-type` to `application/json` and use a Text body like:

```json
{"title":"Shopping","text":"PROVIDED INPUT"}
```

In Shortcuts, build that JSON with **Text** actions, substituting the Ask for Input result.

## Local checks

```bash
npm test
npx cdk synth
```

## Tear down

The notes bucket uses `RemovalPolicy.RETAIN` so notes survive stack deletion. Empty/delete the bucket in the S3 console (or CLI) if you want it gone, then:

```bash
npx cdk destroy
```

import { createHash, randomUUID, timingSafeEqual } from 'node:crypto';
import { PutObjectCommand, S3Client } from '@aws-sdk/client-s3';
import {
  GetSecretValueCommand,
  SecretsManagerClient,
} from '@aws-sdk/client-secrets-manager';
import type {
  APIGatewayProxyEventV2,
  APIGatewayProxyResultV2,
} from 'aws-lambda';

const s3 = new S3Client({});
const secrets = new SecretsManagerClient({});

let cachedApiKey: string | undefined;

interface NotePayload {
  text: string;
  title?: string;
  tags?: string[];
}

function jsonResponse(
  statusCode: number,
  body: Record<string, unknown>,
): APIGatewayProxyResultV2 {
  return {
    statusCode,
    headers: {
      'content-type': 'application/json',
    },
    body: JSON.stringify(body),
  };
}

function headerValue(
  headers: APIGatewayProxyEventV2['headers'] | undefined,
  name: string,
): string | undefined {
  if (!headers) return undefined;
  const target = name.toLowerCase();
  for (const [key, value] of Object.entries(headers)) {
    if (key.toLowerCase() === target && value) {
      return value;
    }
  }
  return undefined;
}

function safeEqual(a: string, b: string): boolean {
  const aHash = createHash('sha256').update(a).digest();
  const bHash = createHash('sha256').update(b).digest();
  return timingSafeEqual(aHash, bHash);
}

async function getExpectedApiKey(): Promise<string> {
  if (cachedApiKey) {
    return cachedApiKey;
  }

  const secretArn = process.env.API_KEY_SECRET_ARN;
  if (!secretArn) {
    throw new Error('API_KEY_SECRET_ARN is not configured');
  }

  const result = await secrets.send(
    new GetSecretValueCommand({ SecretId: secretArn }),
  );
  const value = result.SecretString;
  if (!value) {
    throw new Error('API key secret is empty');
  }

  cachedApiKey = value;
  return value;
}

function decodeBody(event: APIGatewayProxyEventV2): string {
  if (!event.body) {
    return '';
  }
  if (event.isBase64Encoded) {
    return Buffer.from(event.body, 'base64').toString('utf8');
  }
  return event.body;
}

function parsePayload(event: APIGatewayProxyEventV2): NotePayload {
  const contentType = (
    headerValue(event.headers, 'content-type') ?? ''
  ).toLowerCase();
  const raw = decodeBody(event).trim();

  if (!raw) {
    throw new Error('Note text is required');
  }

  if (contentType.includes('application/json')) {
    let parsed: unknown;
    try {
      parsed = JSON.parse(raw);
    } catch {
      throw new Error('Request body must be valid JSON');
    }

    if (typeof parsed === 'string') {
      const text = parsed.trim();
      if (!text) throw new Error('Note text is required');
      return { text };
    }

    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      throw new Error('JSON body must be an object with a text field');
    }

    const record = parsed as Record<string, unknown>;
    const textValue = record.text ?? record.note ?? record.content;
    if (typeof textValue !== 'string' || !textValue.trim()) {
      throw new Error('JSON body must include a non-empty text field');
    }

    const title =
      typeof record.title === 'string' && record.title.trim()
        ? record.title.trim()
        : undefined;

    const tags = Array.isArray(record.tags)
      ? record.tags.filter((tag): tag is string => typeof tag === 'string')
      : undefined;

    return { text: textValue.trim(), title, tags };
  }

  // text/plain and anything else: treat the whole body as the note
  return { text: raw };
}

function slugify(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 40);
}

function buildObjectKey(createdAt: Date, title: string | undefined): string {
  const yyyy = createdAt.getUTCFullYear();
  const mm = String(createdAt.getUTCMonth() + 1).padStart(2, '0');
  const dd = String(createdAt.getUTCDate()).padStart(2, '0');
  const hh = String(createdAt.getUTCHours()).padStart(2, '0');
  const mi = String(createdAt.getUTCMinutes()).padStart(2, '0');
  const ss = String(createdAt.getUTCSeconds()).padStart(2, '0');
  const id = randomUUID().slice(0, 8);
  const slug = title ? slugify(title) : 'note';
  const label = slug || 'note';
  return `notes/${yyyy}/${mm}/${dd}/${hh}${mi}${ss}-${label}-${id}.md`;
}

function toMarkdown(payload: NotePayload, createdAt: Date, id: string): string {
  const lines = [
    '---',
    `id: ${id}`,
    `createdAt: ${createdAt.toISOString()}`,
    'source: iphone-shortcuts',
  ];
  if (payload.title) {
    lines.push(`title: ${JSON.stringify(payload.title)}`);
  }
  if (payload.tags?.length) {
    lines.push(`tags: ${JSON.stringify(payload.tags)}`);
  }
  lines.push('---', '', payload.text, '');
  return lines.join('\n');
}

export async function handler(
  event: APIGatewayProxyEventV2,
): Promise<APIGatewayProxyResultV2> {
  const method = event.requestContext.http.method;
  if (method === 'GET' && event.rawPath.endsWith('/health')) {
    return jsonResponse(200, { ok: true });
  }

  if (method !== 'POST') {
    return jsonResponse(405, { ok: false, error: 'Method not allowed' });
  }

  try {
    const providedKey = headerValue(event.headers, 'x-api-key');
    if (!providedKey) {
      return jsonResponse(401, {
        ok: false,
        error: 'Missing x-api-key header',
      });
    }

    const expectedKey = await getExpectedApiKey();
    if (!safeEqual(providedKey, expectedKey)) {
      return jsonResponse(401, { ok: false, error: 'Invalid API key' });
    }

    const bucketName = process.env.NOTES_BUCKET_NAME;
    if (!bucketName) {
      throw new Error('NOTES_BUCKET_NAME is not configured');
    }

    const payload = parsePayload(event);
    const createdAt = new Date();
    const id = randomUUID();
    const key = buildObjectKey(createdAt, payload.title);
    const body = toMarkdown(payload, createdAt, id);

    await s3.send(
      new PutObjectCommand({
        Bucket: bucketName,
        Key: key,
        Body: body,
        ContentType: 'text/markdown; charset=utf-8',
        Metadata: {
          source: 'iphone-shortcuts',
          noteid: id,
          ...(payload.title ? { title: payload.title.slice(0, 100) } : {}),
        },
      }),
    );

    return jsonResponse(201, {
      ok: true,
      id,
      bucket: bucketName,
      key,
      createdAt: createdAt.toISOString(),
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Unknown error';
    if (
      message.includes('required') ||
      message.includes('valid JSON') ||
      message.includes('text field')
    ) {
      return jsonResponse(400, { ok: false, error: message });
    }
    console.error('capture-note failed', error);
    return jsonResponse(500, { ok: false, error: 'Failed to store note' });
  }
}

/** Test helpers exported for unit tests */
export const __test__ = {
  parsePayload,
  buildObjectKey,
  toMarkdown,
  safeEqual,
  resetCache() {
    cachedApiKey = undefined;
  },
};

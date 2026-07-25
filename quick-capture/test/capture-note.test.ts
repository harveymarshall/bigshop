import type { APIGatewayProxyEventV2 } from 'aws-lambda';
import { __test__ } from '../lambda/capture-note';

function makeEvent(
  overrides: Partial<APIGatewayProxyEventV2> & {
    body?: string;
    headers?: Record<string, string>;
  } = {},
): APIGatewayProxyEventV2 {
  return {
    version: '2.0',
    routeKey: 'POST /notes',
    rawPath: '/notes',
    rawQueryString: '',
    headers: overrides.headers ?? { 'content-type': 'text/plain' },
    requestContext: {
      accountId: '123',
      apiId: 'api',
      domainName: 'example.execute-api.us-east-1.amazonaws.com',
      domainPrefix: 'example',
      http: {
        method: 'POST',
        path: '/notes',
        protocol: 'HTTP/1.1',
        sourceIp: '127.0.0.1',
        userAgent: 'jest',
      },
      requestId: 'req',
      routeKey: 'POST /notes',
      stage: '$default',
      time: '25/Jul/2026:00:00:00 +0000',
      timeEpoch: Date.now(),
    },
    isBase64Encoded: false,
    body: overrides.body ?? 'hello from shortcut',
    ...overrides,
  } as APIGatewayProxyEventV2;
}

describe('capture-note helpers', () => {
  test('parses plain text bodies', () => {
    const payload = __test__.parsePayload(
      makeEvent({
        body: '  Buy oat milk  ',
        headers: { 'content-type': 'text/plain' },
      }),
    );
    expect(payload).toEqual({ text: 'Buy oat milk' });
  });

  test('parses JSON bodies with optional title and tags', () => {
    const payload = __test__.parsePayload(
      makeEvent({
        body: JSON.stringify({
          text: 'Try a pasta night',
          title: 'Meal idea',
          tags: ['meals', 'dinner'],
        }),
        headers: { 'content-type': 'application/json' },
      }),
    );
    expect(payload).toEqual({
      text: 'Try a pasta night',
      title: 'Meal idea',
      tags: ['meals', 'dinner'],
    });
  });

  test('rejects empty JSON text', () => {
    expect(() =>
      __test__.parsePayload(
        makeEvent({
          body: JSON.stringify({ text: '   ' }),
          headers: { 'content-type': 'application/json' },
        }),
      ),
    ).toThrow(/non-empty text field/i);
  });

  test('builds dated object keys', () => {
    const key = __test__.buildObjectKey(
      new Date('2026-07-25T14:30:05.000Z'),
      'Meal Idea!',
    );
    expect(key).toMatch(
      /^notes\/2026\/07\/25\/143005-meal-idea-[0-9a-f]{8}\.md$/,
    );
  });

  test('renders markdown with front matter', () => {
    const md = __test__.toMarkdown(
      { text: 'Hello', title: 'Title', tags: ['a'] },
      new Date('2026-07-25T00:00:00.000Z'),
      'abc',
    );
    expect(md).toContain('id: abc');
    expect(md).toContain('title: "Title"');
    expect(md).toContain('tags: ["a"]');
    expect(md).toContain('Hello');
  });

  test('compares api keys safely', () => {
    expect(__test__.safeEqual('same-key', 'same-key')).toBe(true);
    expect(__test__.safeEqual('same-key', 'other-key')).toBe(false);
  });
});

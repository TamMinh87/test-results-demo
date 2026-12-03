import { test, expect } from '@playwright/test';
import { uniqueEmail } from './helpers';

test.describe('API contract: headers, errors, idempotency', () => {
  test('a user has exactly id, name, email and age', async ({ request }) => {
    const user = await (await request.get('/users/1')).json();
    expect(Object.keys(user).sort()).toEqual(['age', 'email', 'id', 'name']);
    expect(user).toEqual({
      id: expect.any(Number), name: expect.any(String), email: expect.any(String), age: expect.any(Number),
    });
  });

  test('X-Request-ID is echoed back', async ({ request }) => {
    const res = await request.get('/health', { headers: { 'X-Request-ID': 'pw-trace-123' } });
    expect(res.headers()['x-request-id']).toBe('pw-trace-123');
  });

  test('X-Request-ID is generated when missing', async ({ request }) => {
    const res = await request.get('/health');
    expect(res.headers()['x-request-id']).toMatch(/^[0-9a-f]{32}$/);
  });

  test('an unknown route returns a JSON 404', async ({ request }) => {
    const res = await request.get('/does-not-exist');
    expect(res.status()).toBe(404);
    expect(res.headers()['content-type']).toContain('application/json');
    expect(await res.json()).toEqual({ detail: 'Not Found' });
  });

  test('a wrong method returns 405', async ({ request }) => {
    expect((await request.put('/health')).status()).toBe(405);
  });

  test('malformed JSON returns 422 with the error location', async ({ request }) => {
    const res = await request.post('/users', { headers: { 'Content-Type': 'application/json' }, data: Buffer.from('{"name": "broken",') });
    expect(res.status()).toBe(422);
    expect((await res.json()).detail[0].type).toBe('json_invalid');
  });

  test('retrying a create with the same Idempotency-Key returns the same user', async ({ request }) => {
    const key = `pw-${Date.now()}`;
    const data = { name: 'Idempotent', email: uniqueEmail('idem'), age: 30 };
    const first = await request.post('/users', { data, headers: { 'Idempotency-Key': key } });
    const retry = await request.post('/users', { data, headers: { 'Idempotency-Key': key } });
    expect(retry.status()).toBe(201);
    expect((await retry.json()).id).toBe((await first.json()).id);
    expect(retry.headers()['idempotent-replayed']).toBe('true');
  });

  test('reusing an Idempotency-Key with a different body returns 409', async ({ request }) => {
    const key = `pw-${Date.now()}-b`;
    await request.post('/users', { data: { name: 'A', email: uniqueEmail('idem'), age: 30 }, headers: { 'Idempotency-Key': key } });
    const res = await request.post('/users', { data: { name: 'B', email: uniqueEmail('idem'), age: 30 }, headers: { 'Idempotency-Key': key } });
    expect(res.status()).toBe(409);
  });
});

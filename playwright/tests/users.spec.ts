import { test, expect } from '@playwright/test';

const uniqueEmail = (tag: string) => `${tag}.${Date.now()}.${Math.floor(Math.random() * 1e6)}@example.com`;

test.describe('Users API', () => {
  test('GET /users returns the first page of 10', async ({ request }) => {
    const res = await request.get('/users');
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body).toMatchObject({ page: 1, limit: 10 });
    expect(body.data).toHaveLength(10);
  });

  test('POST /users creates a user that can be fetched', async ({ request }) => {
    const email = uniqueEmail('pw');
    const created = await request.post('/users', { data: { name: 'Playwright', email, age: 33 } });
    expect(created.status()).toBe(201);
    const { id } = await created.json();

    const fetched = await request.get(`/users/${id}`);
    expect(await fetched.json()).toMatchObject({ id, email, age: 33 });
  });

  for (const [age, expected] of [[17, 422], [18, 201], [120, 201], [121, 422]] as const) {
    test(`POST /users with age ${age} returns ${expected}`, async ({ request }) => {
      const res = await request.post('/users', { data: { name: 'Boundary', email: uniqueEmail('age'), age } });
      expect(res.status()).toBe(expected);
    });
  }

  test('GET /users/:id returns 404 for an unknown id', async ({ request }) => {
    const res = await request.get('/users/999999');
    expect(res.status()).toBe(404);
    expect(await res.json()).toEqual({ detail: 'User not found' });
  });

  test('DELETE /users/:id without an API key returns 401', async ({ request }) => {
    const res = await request.delete('/users/1');
    expect(res.status()).toBe(401);
  });

  test('GET /users rejects limit above 50 (BUG-101)', async ({ request }) => {
    // Known bug: the API accepts up to 100. test.fail() keeps the run green while the bug is open,
    // and turns red the day someone fixes it, so the annotation gets removed.
    test.fail(true, 'BUG-101: limit is not capped at 50');
    const res = await request.get('/users?limit=51');
    expect(res.status()).toBe(422);
  });

  test.skip('PATCH /users/:id updates the email', async () => {
    // Endpoint not built yet. Kept as a skipped placeholder so it shows up in reports.
  });
});

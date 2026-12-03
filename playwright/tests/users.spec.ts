import { test, expect } from '@playwright/test';
import { createUser, uniqueEmail } from './helpers';

test.describe('Users API: create, read, update', () => {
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

  test('POST /users stores the email in lower case', async ({ request }) => {
    const user = await createUser(request, { email: uniqueEmail('MiXeD').toUpperCase() });
    expect(user.email).toBe(user.email.toLowerCase());
  });

  test('POST /users rejects a duplicate email, ignoring case', async ({ request }) => {
    const user = await createUser(request);
    const res = await request.post('/users', { data: { name: 'Copy', email: user.email.toUpperCase(), age: 30 } });
    expect(res.status()).toBe(409);
  });

  test('POST /users rejects a missing required field', async ({ request }) => {
    const res = await request.post('/users', { data: { name: 'No email', age: 30 } });
    expect(res.status()).toBe(422);
    const body = await res.json();
    expect(body.detail[0]).toMatchObject({ type: 'missing', loc: ['body', 'email'] });
  });

  test('GET /users/:id returns 404 for an unknown id', async ({ request }) => {
    const res = await request.get('/users/999999');
    expect(res.status()).toBe(404);
    expect(await res.json()).toEqual({ detail: 'User not found' });
  });

  test('PATCH /users/:id updates only the fields sent', async ({ request }) => {
    const user = await createUser(request);
    const res = await request.patch(`/users/${user.id}`, { data: { age: 50 } });
    expect(res.status()).toBe(200);
    expect(await res.json()).toEqual({ ...user, age: 50 });
  });

  test('PATCH /users/:id rejects an invalid email', async ({ request }) => {
    const user = await createUser(request);
    const res = await request.patch(`/users/${user.id}`, { data: { email: 'not-an-email' } });
    expect(res.status()).toBe(422);
  });

  test("PATCH /users/:id rejects another user's email", async ({ request }) => {
    const [first, second] = [await createUser(request), await createUser(request)];
    const res = await request.patch(`/users/${second.id}`, { data: { email: first.email } });
    expect(res.status()).toBe(409);
  });

  test('PATCH /users/:id with an empty body returns 422 (BUG-103)', async ({ request }) => {
    // Open bug, not triaged yet: the API answers 200 and changes nothing. Unlike BUG-101 this
    // test is not marked test.fail(), so it keeps the run red until someone looks at it.
    const user = await createUser(request);
    const res = await request.patch(`/users/${user.id}`, { data: {} });
    expect(res.status()).toBe(422);
  });

  test('PATCH /users/:id returns 404 for an unknown id', async ({ request }) => {
    const res = await request.patch('/users/999999', { data: { age: 30 } });
    expect(res.status()).toBe(404);
  });

  test.skip('GET /users/export returns a CSV file', async () => {
    // Endpoint not built yet. Kept as a skipped placeholder so it shows up in reports.
  });
});

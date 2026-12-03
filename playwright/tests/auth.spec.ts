import { test, expect } from '@playwright/test';
import { ADMIN_KEY, VIEWER_KEY, createUser } from './helpers';

test.describe('Auth and roles on DELETE /users/:id', () => {
  test('no API key returns 401', async ({ request }) => {
    expect((await request.delete('/users/1')).status()).toBe(401);
  });

  test('an unknown API key returns 401', async ({ request }) => {
    const res = await request.delete('/users/1', { headers: { 'X-API-Key': 'not-a-key' } });
    expect(res.status()).toBe(401);
  });

  test('the viewer role returns 403', async ({ request }) => {
    const res = await request.delete('/users/1', { headers: { 'X-API-Key': VIEWER_KEY } });
    expect(res.status()).toBe(403);
    expect(await res.json()).toEqual({ detail: 'Admin role required' });
  });

  test('the admin role deletes the user, and it is gone afterwards', async ({ request }) => {
    const user = await createUser(request);
    const res = await request.delete(`/users/${user.id}`, { headers: { 'X-API-Key': ADMIN_KEY } });
    expect(res.status()).toBe(204);
    expect((await request.get(`/users/${user.id}`)).status()).toBe(404);
  });

  test('deleting an unknown user returns 404', async ({ request }) => {
    const res = await request.delete('/users/999999', { headers: { 'X-API-Key': ADMIN_KEY } });
    expect(res.status()).toBe(404);
  });
});

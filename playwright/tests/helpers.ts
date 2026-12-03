import { APIRequestContext, expect } from '@playwright/test';

export const ADMIN_KEY = process.env.API_KEY ?? 'demo-key';
export const VIEWER_KEY = process.env.VIEWER_API_KEY ?? 'viewer-key';

export const uniqueEmail = (tag: string) =>
  `${tag}.${Date.now()}.${Math.floor(Math.random() * 1e6)}@example.com`;

/** Creates a fresh user so a test never depends on (or changes) seed data. */
export async function createUser(request: APIRequestContext, overrides: Record<string, unknown> = {}) {
  const res = await request.post('/users', { data: { name: 'Playwright', email: uniqueEmail('pw'), age: 33, ...overrides } });
  expect(res.status()).toBe(201);
  return res.json();
}

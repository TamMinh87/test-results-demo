import { test, expect } from '@playwright/test';

test.describe('Orders and reports API', () => {
  test('GET /orders/latest returns a shipped order', async ({ request }) => {
    // Depends on a flaky order service (FLAKY_RATE). Expect this one in the "flaky tests" panel.
    const res = await request.get('/orders/latest');
    expect(res.status()).toBe(200);
    expect((await res.json()).status).toBe('shipped');
  });

  test('GET /reports/summary answers within 1 second', async ({ request }) => {
    const started = Date.now();
    const res = await request.get('/reports/summary');
    expect(res.status()).toBe(200);
    expect(Date.now() - started).toBeLessThan(1000);
  });
});

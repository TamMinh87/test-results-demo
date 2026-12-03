import { test, expect } from '@playwright/test';

test.describe('Orders and reports API', () => {
  test('GET /orders/latest returns a shipped order', async ({ request }) => {
    // Depends on a flaky order service (FLAKY_RATE). Expect this one in the "flaky tests" panel.
    const res = await request.get('/orders/latest');
    expect(res.status()).toBe(200);
    expect((await res.json()).status).toBe('shipped');
  });

  for (const status of ['pending', 'paid', 'shipped', 'cancelled']) {
    test(`GET /orders?status=${status} returns only ${status} orders`, async ({ request }) => {
      const body = await (await request.get(`/orders?status=${status}`)).json();
      expect(body.total).toBe(body.data.length);
      for (const order of body.data) expect(order.status).toBe(status);
    });
  }

  test('GET /orders?status=lost is rejected', async ({ request }) => {
    expect((await request.get('/orders?status=lost')).status()).toBe(422);
  });

  test('GET /orders/:id returns one order', async ({ request }) => {
    const res = await request.get('/orders/1002');
    expect(res.status()).toBe(200);
    expect(await res.json()).toMatchObject({ id: 1002, total: expect.any(Number) });
  });

  test('GET /orders/:id returns 404 for an unknown order', async ({ request }) => {
    expect((await request.get('/orders/9')).status()).toBe(404);
  });

  test('GET /reports/summary answers within 1 second', async ({ request }) => {
    // Mildly flaky: about 1 call in 20 is slower than the budget.
    const started = Date.now();
    const res = await request.get('/reports/summary');
    expect(res.status()).toBe(200);
    expect(Date.now() - started).toBeLessThan(1000);
  });

  test('GET /health reports a semantic version', async ({ request }) => {
    expect((await (await request.get('/health')).json()).version).toMatch(/^\d+\.\d+\.\d+$/);
  });
});

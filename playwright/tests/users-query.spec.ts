import { test, expect } from '@playwright/test';

test.describe('Users API: paging, sorting, filtering', () => {
  test('GET /users returns the first page of 10', async ({ request }) => {
    const res = await request.get('/users');
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(body).toMatchObject({ page: 1, limit: 10 });
    expect(body.data).toHaveLength(10);
  });

  test('page 2 continues where page 1 stopped', async ({ request }) => {
    const page1 = await (await request.get('/users?limit=5')).json();
    const page2 = await (await request.get('/users?limit=5&page=2')).json();
    expect(page2.data[0].id).toBeGreaterThan(page1.data[4].id);
  });

  for (const [query, expected] of [['limit=0', 422], ['limit=1', 200], ['limit=50', 200], ['page=0', 422], ['page=abc', 422]] as const) {
    test(`GET /users?${query} returns ${expected}`, async ({ request }) => {
      expect((await request.get(`/users?${query}`)).status()).toBe(expected);
    });
  }

  test('GET /users rejects limit above 50 (BUG-101)', async ({ request }) => {
    // Known bug: the API accepts up to 100. test.fail() keeps the run green while the bug is open,
    // and turns red the day someone fixes it, so the annotation gets removed.
    test.fail(true, 'BUG-101: limit is not capped at 50');
    const res = await request.get('/users?limit=51');
    expect(res.status()).toBe(422);
  });

  for (const sort of ['age', '-age', 'name', '-id']) {
    test(`GET /users?sort=${sort} returns users in that order`, async ({ request }) => {
      const { data } = await (await request.get(`/users?sort=${sort}&limit=50`)).json();
      const field = sort.replace('-', '');
      const values = data.map((u: Record<string, string | number>) => u[field]);
      const sorted = [...values].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
      expect(values).toEqual(sort.startsWith('-') ? sorted.reverse() : sorted);
    });
  }

  test('GET /users?sort=email is rejected', async ({ request }) => {
    const res = await request.get('/users?sort=email');
    expect(res.status()).toBe(422);
    expect((await res.json()).detail[0].loc).toEqual(['query', 'sort']);
  });

  test('GET /users?name= matches part of the name, ignoring case', async ({ request }) => {
    const { data } = await (await request.get('/users?name=SEED%20USER')).json();
    expect(data.length).toBeGreaterThan(0);
    for (const user of data) expect(user.name.toLowerCase()).toContain('seed user');
  });

  test('GET /users?min_age= filters out younger users', async ({ request }) => {
    const { data } = await (await request.get('/users?min_age=30&limit=50')).json();
    for (const user of data) expect(user.age).toBeGreaterThanOrEqual(30);
  });

  test('GET /users with a filter that matches nothing returns an empty page', async ({ request }) => {
    const body = await (await request.get('/users?name=nobody-has-this-name')).json();
    expect(body).toMatchObject({ total: 0, data: [] });
  });
});

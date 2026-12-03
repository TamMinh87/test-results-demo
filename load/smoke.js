// k6 smoke load test: 5 virtual users for 15 s against the read endpoints.
// handleSummary writes thresholds as JUnit, so load results land in the same results DB.
import http from 'k6/http';
import { check, sleep } from 'k6';
import { jUnit, textSummary } from 'https://jslib.k6.io/k6-summary/0.0.2/index.js';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

export const options = {
  vus: 5,
  duration: '15s',
  thresholds: {
    'http_req_failed{endpoint:users}': ['rate<0.01'],
    'http_req_duration{endpoint:users}': ['p(95)<300'],
    checks: ['rate>0.95'],
  },
};

export default function () {
  const list = http.get(`${BASE_URL}/users?limit=20`, { tags: { endpoint: 'users' } });
  check(list, { 'list users is 200': (r) => r.status === 200 });

  const one = http.get(`${BASE_URL}/users/1`, { tags: { endpoint: 'users' } });
  check(one, { 'get user is 200': (r) => r.status === 200 });

  sleep(0.5);
}

export function handleSummary(data) {
  return {
    stdout: textSummary(data, { indent: ' ', enableColors: true }),
    'results/k6.xml': jUnit(data, { name: 'k6 smoke' }),
  };
}

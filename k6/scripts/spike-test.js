/**
 * Spike test: sudden dinner-rush surge (10 -> 200 -> 10 VUs) verifying graceful recovery.
 *
 * Run:
 *   k6 run -e BASE_URL=http://localhost:8000 k6/scripts/spike-test.js
 */
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

export const options = {
  stages: [
    { duration: '20s', target: 10 },  // Normal baseline
    { duration: '10s', target: 200 }, // Sudden dinner-rush spike!
    { duration: '1m', target: 200 },  // Hold spike
    { duration: '10s', target: 10 },  // Drop back down
    { duration: '30s', target: 10 },  // Observe recovery
    { duration: '10s', target: 0 },   // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<1000', 'p(99)<2000'],
    http_req_failed: ['rate<0.05'],
  },
};

export default function () {
  const res = http.get(`${BASE_URL}/api/restaurants?city=Mumbai&limit=10`);
  check(res, {
    'status is 200': (r) => r.status === 200,
    'has X-Request-ID': (r) => Boolean(r.headers['X-Request-Id']),
  });
  sleep(0.5);
}

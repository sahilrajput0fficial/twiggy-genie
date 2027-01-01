/**
 * Smoke test: quick 1-VU sanity check confirming core endpoints respond cleanly.
 *
 * Run:
 *   k6 run -e BASE_URL=http://localhost:8000 k6/scripts/smoke-test.js
 */
import http from 'k6/http';
import { check, group, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

export const options = {
  vus: 1,
  duration: '30s',
  thresholds: {
    http_req_duration: ['p(95)<500', 'p(99)<1000'],
    http_req_failed: ['rate<0.01'],
    checks: ['rate>0.99'],
  },
};

export default function () {
  group('Health & Request ID', () => {
    const res = http.get(`${BASE_URL}/health`);
    check(res, {
      'health status is 200': (r) => r.status === 200,
      'health body ok=true': (r) => r.json('ok') === true,
      'has X-Request-ID header': (r) => Boolean(r.headers['X-Request-Id']),
    });
  });

  group('Browse Restaurants', () => {
    const res = http.get(`${BASE_URL}/api/restaurants?city=Mumbai&limit=10`);
    check(res, {
      'restaurants status is 200': (r) => r.status === 200,
      'has X-Cache header': (r) =>
        r.headers['X-Cache'] === 'HIT' || r.headers['X-Cache'] === 'MISS',
      'returns restaurants array': (r) => Array.isArray(r.json('restaurants')),
    });
  });

  group('Prometheus Metrics', () => {
    const res = http.get(`${BASE_URL}/metrics`);
    check(res, {
      'metrics status is 200': (r) => r.status === 200,
      'exposes twiggy_http_requests_total': (r) =>
        r.body.includes('twiggy_http_requests_total'),
    });
  });

  sleep(1);
}

/**
 * Rate-limit verification test: proves /api/auth/login enforces 10 req / 60s per IP,
 * preserves X-RateLimit-* + Retry-After headers, returns pure { error: ... } JSON on 429,
 * and does NOT block a separate client IP.
 *
 * Run:
 *   k6 run -e BASE_URL=http://localhost:8000 k6/scripts/rate-limit-test.js
 */
import http from 'k6/http';
import { check, group } from 'k6';
import { Counter } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';
const AUTH_LIMIT = Number(__ENV.AUTH_LIMIT || 10);

const allowedCount = new Counter('ratelimit_allowed');
const blockedCount = new Counter('ratelimit_blocked_429');

export const options = {
  vus: 1,
  iterations: 1,
  thresholds: {
    checks: ['rate==1.0'], // Every single rate-limit assertion MUST pass
    ratelimit_allowed: [`count==${AUTH_LIMIT}`],
    ratelimit_blocked_429: ['count==3'],
  },
};

export default function () {
  // Unique synthetic IP per run so repeat test runs start with a fresh Redis window
  const runSeed = Math.floor(Math.random() * 200) + 1;
  const attackerIp = `203.0.113.${runSeed}`;
  const cleanIp = `198.51.100.${runSeed}`;
  const payload = JSON.stringify({
    email: 'ratelimit-probe@example.com',
    password: 'wrong-password',
  });

  group('Burst within limit (1..10)', () => {
    for (let i = 1; i <= AUTH_LIMIT; i++) {
      const res = http.post(`${BASE_URL}/api/auth/login`, payload, {
        headers: {
          'Content-Type': 'application/json',
          'X-Forwarded-For': attackerIp,
        },
        responseCallback: http.expectedStatuses(401),
      });

      const ok = check(res, {
        [`req ${i} returns 401 (not 429)`]: (r) => r.status === 401,
        [`req ${i} sets X-RateLimit-Limit=${AUTH_LIMIT}`]: (r) =>
          r.headers['X-Ratelimit-Limit'] === String(AUTH_LIMIT),
        [`req ${i} decrements X-RateLimit-Remaining`]: (r) =>
          r.headers['X-Ratelimit-Remaining'] === String(AUTH_LIMIT - i),
      });
      if (ok) allowedCount.add(1);
    }
  });

  group('Burst over limit (11..13 must be 429)', () => {
    for (let j = 1; j <= 3; j++) {
      const res = http.post(`${BASE_URL}/api/auth/login`, payload, {
        headers: {
          'Content-Type': 'application/json',
          'X-Forwarded-For': attackerIp,
        },
        responseCallback: http.expectedStatuses(429),
      });

      const ok = check(res, {
        [`overflow ${j} returns 429`]: (r) => r.status === 429,
        [`overflow ${j} has Retry-After > 0`]: (r) =>
          Number(r.headers['Retry-After'] || 0) > 0,
        [`overflow ${j} uses pure error envelope`]: (r) => {
          const body = r.json();
          return body && !body.detail && body.error && body.error.code === 'http_429';
        },
      });
      if (ok) blockedCount.add(1);
    }
  });

  group('Separate IP stays unblocked', () => {
    const res = http.post(`${BASE_URL}/api/auth/login`, payload, {
      headers: {
        'Content-Type': 'application/json',
        'X-Forwarded-For': cleanIp,
      },
      responseCallback: http.expectedStatuses(401),
    });

    check(res, {
      'clean IP is NOT blocked (401)': (r) => r.status === 401,
      'clean IP has remaining=9': (r) =>
        r.headers['X-Ratelimit-Remaining'] === String(AUTH_LIMIT - 1),
    });
  });
}

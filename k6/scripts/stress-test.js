/**
 * Stress test: ramp steadily from 50 -> 100 -> 200 -> 300 -> 400 -> 0 VUs
 * to discover Twiggy's real throughput ceiling & breaking point.
 *
 * Mixes 80% cached browse traffic with 20% cache-miss filter variations so we
 * stress FastAPI workers, Redis, AND PostgreSQL connection pooling together
 * (without hammering external LLM/embedding API quotas).
 *
 * Run:
 *   docker run --rm -i --network twiggy_default grafana/k6 run -e BASE_URL=http://backend:8000 - < k6/scripts/stress-test.js
 */
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';
const cacheMissRate = new Rate('twiggy_cache_misses');

export const options = {
  stages: [
    { duration: '20s', target: 50 },  // Moderate load
    { duration: '30s', target: 100 }, // Heavy load
    { duration: '30s', target: 200 }, // Very heavy load
    { duration: '30s', target: 300 }, // Extreme load
    { duration: '30s', target: 400 }, // Breaking-point probe
    { duration: '30s', target: 0 },   // Cool down & verify recovery
  ],
  thresholds: {
    http_req_duration: ['p(95)<1500', 'p(99)<3000'],
    http_req_failed: ['rate<0.05'],
  },
};

const CITIES = ['Mumbai', 'Delhi', 'Hyderabad', 'Bangalore', 'Pune'];

export default function () {
  const city = CITIES[__VU % CITIES.length];
  // 20% of requests vary min_rating slightly to force realistic Postgres cache misses
  const forceMiss = Math.random() < 0.2;
  const url = forceMiss
    ? `${BASE_URL}/api/restaurants?city=${city}&min_rating=${(3 + (Math.floor(Math.random() * 19) / 10)).toFixed(1)}&limit=12`
    : `${BASE_URL}/api/restaurants?city=${city}&limit=12`;

  const res = http.get(url, { tags: { traffic: forceMiss ? 'cache_miss' : 'cache_hit' } });

  check(res, {
    'status is 200': (r) => r.status === 200,
    'has X-Request-ID': (r) => Boolean(r.headers['X-Request-Id']),
  });
  cacheMissRate.add(res.headers['X-Cache'] === 'MISS');

  sleep(0.2); // Short think time to push real concurrency & throughput!
}

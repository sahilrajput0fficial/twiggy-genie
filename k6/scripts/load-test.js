/**
 * Load test: realistic multi-scenario traffic testing Cache-Aside, browse, and search.
 *
 * Run:
 *   k6 run -e BASE_URL=http://localhost:8000 k6/scripts/load-test.js
 *   k6 run --out json=k6/results/load-output.json k6/scripts/load-test.js
 */
import http from 'k6/http';
import { check, group, sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'http://localhost:8000';

// Custom metrics
const errorRate = new Rate('twiggy_errors');
const cacheHitRate = new Rate('twiggy_cache_hits');
const browseDuration = new Trend('twiggy_browse_duration_ms', true);
const searchDuration = new Trend('twiggy_search_duration_ms', true);
const totalChecks = new Counter('twiggy_custom_requests');

const CITIES = ['Mumbai', 'Delhi', 'Hyderabad'];
const SEARCH_QUERIES = ['paneer', 'biryni', 'dal', 'tasty spicy food', 'dosa'];

export const options = {
  scenarios: {
    browse_restaurants: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '30s', target: 40 },  // Warm up cache & ramp
        { duration: '1m30s', target: 100 }, // Production steady load
        { duration: '30s', target: 0 },   // Graceful ramp down
      ],
      gracefulRampDown: '15s',
      exec: 'browseRestaurants',
    },
    hybrid_search: {
      executor: 'constant-arrival-rate',
      rate: 5, // 5 searches/sec
      timeUnit: '1s',
      duration: '1m30s',
      preAllocatedVUs: 10,
      maxVUs: 40,
      startTime: '20s',
      exec: 'searchDishes',
    },
  },
  thresholds: {
    'http_req_duration{scenario:browse_restaurants}': ['p(95)<300', 'p(99)<800'],
    'http_req_duration{scenario:hybrid_search}': ['p(95)<2500'],
    http_req_failed: ['rate<0.01'],
    twiggy_errors: ['rate<0.02'],
    twiggy_cache_hits: ['rate>0.70'], // Warm cache should serve >70% of browse requests
  },
};

export function browseRestaurants() {
  const city = CITIES[__VU % CITIES.length];

  group('Browse City Restaurants', () => {
    const start = Date.now();
    const res = http.get(`${BASE_URL}/api/restaurants?city=${city}&limit=12`, {
      tags: { endpoint: 'restaurants' },
    });
    browseDuration.add(Date.now() - start);
    totalChecks.add(1);

    const ok = check(res, {
      'browse status is 200': (r) => r.status === 200,
      'browse has X-Request-ID': (r) => Boolean(r.headers['X-Request-Id']),
      'browse returns restaurants': (r) => Array.isArray(r.json('restaurants')),
    });
    errorRate.add(!ok);
    cacheHitRate.add(res.headers['X-Cache'] === 'HIT');
  });

  sleep(Math.random() * 0.6 + 0.2);
}

export function searchDishes() {
  const q = SEARCH_QUERIES[Math.floor(Math.random() * SEARCH_QUERIES.length)];

  group('Hybrid Dish Search', () => {
    const start = Date.now();
    const res = http.get(
      `${BASE_URL}/api/restaurants/dishes?query=${encodeURIComponent(q)}&mode=hybrid&limit=10`,
      { tags: { endpoint: 'search_dishes' } },
    );
    searchDuration.add(Date.now() - start);
    totalChecks.add(1);

    const ok = check(res, {
      'search status is 200': (r) => r.status === 200,
      'search returns dishes array': (r) => Array.isArray(r.json('dishes')),
    });
    errorRate.add(!ok);
  });

  sleep(0.5);
}

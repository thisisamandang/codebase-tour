import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { Router } from '../src/router.js';

const handler = () => ({ status: 200, body: {} });

describe('Router.resolve', () => {
  const router = new Router();
  router.get('/products', handler);
  router.get('/products/:id', handler);
  router.post('/orders', handler);

  it('matches static paths', () => {
    assert.equal(router.resolve('GET', '/products').handler, handler);
  });

  it('extracts and decodes path params', () => {
    const { params } = router.resolve('GET', '/products/desk%20lamp');
    assert.deepEqual(params, { id: 'desk lamp' });
  });

  it('does not match paths with a different number of segments', () => {
    assert.deepEqual(router.resolve('GET', '/products/a/b'), { allowed: [] });
    assert.deepEqual(router.resolve('GET', '/'), { allowed: [] });
  });

  it('reports which methods are allowed when only the method is wrong', () => {
    assert.deepEqual(router.resolve('GET', '/orders'), { allowed: ['POST'] });
  });

  it('rejects malformed percent-encoding in a param with 400', () => {
    assert.throws(() => router.resolve('GET', '/products/%E0%A4%A'), { status: 400 });
  });
});

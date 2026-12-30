import assert from 'node:assert/strict';
import http from 'node:http';
import { after, before, describe, it } from 'node:test';
import { createApp } from '../src/app.js';
import { loadConfig } from '../src/config.js';
import { createRepository, loadSeed } from '../src/repository.js';

let server;
let baseUrl;
const logLines = [];

before(async () => {
  const { seedPath } = loadConfig({ env: {} });
  const repository = createRepository(loadSeed(seedPath));
  server = http.createServer(createApp({ repository, log: (line) => logLines.push(line) }));
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve) => server.close(resolve));
});

async function call(method, path, body, headers = {}) {
  const init = { method, headers: { ...headers } };
  if (body !== undefined) {
    init.body = typeof body === 'string' ? body : JSON.stringify(body);
    init.headers['Content-Type'] ??= 'application/json';
  }
  const res = await fetch(baseUrl + path, init);
  const text = await res.text();
  return { status: res.status, headers: res.headers, body: text ? JSON.parse(text) : undefined };
}

describe('HTTP API', () => {
  it('GET /health reports ok', async () => {
    const res = await call('GET', '/health');
    assert.equal(res.status, 200);
    assert.deepEqual(res.body, { status: 'ok' });
  });

  it('GET /products lists the seeded catalogue and GET /products/:id returns one', async () => {
    const list = await call('GET', '/products');
    assert.equal(list.status, 200);
    assert.ok(list.body.products.length >= 5);

    const one = await call('GET', '/products/notebook-a5');
    assert.equal(one.status, 200);
    assert.equal(one.body.name, 'A5 Dot-Grid Notebook');

    const missing = await call('GET', '/products/nope');
    assert.equal(missing.status, 404);
    assert.equal(missing.body.error.code, 'product_not_found');
  });

  it('POST /orders creates an order, reserves stock and can be read back', async () => {
    const before = (await call('GET', '/products/pencil-set')).body.stock;

    const created = await call('POST', '/orders', {
      customerName: 'Test Customer',
      items: [{ productId: 'pencil-set', quantity: 4 }],
    });
    assert.equal(created.status, 201);
    assert.equal(created.body.status, 'confirmed');
    assert.equal(created.body.totalCents, 4 * 650);
    assert.equal(created.headers.get('location'), `/orders/${created.body.id}`);

    const after = (await call('GET', '/products/pencil-set')).body.stock;
    assert.equal(after, before - 4);

    const fetched = await call('GET', created.headers.get('location'));
    assert.equal(fetched.status, 200);
    assert.deepEqual(fetched.body, created.body);
  });

  it('POST /orders answers 409 and changes nothing when stock is insufficient', async () => {
    const before = (await call('GET', '/products/desk-lamp')).body.stock;

    const res = await call('POST', '/orders', {
      customerName: 'Test Customer',
      items: [{ productId: 'desk-lamp', quantity: before + 1 }],
    });
    assert.equal(res.status, 409);
    assert.equal(res.body.error.code, 'out_of_stock');
    assert.deepEqual(res.body.error.details, [
      { productId: 'desk-lamp', requested: before + 1, available: before },
    ]);
    assert.equal((await call('GET', '/products/desk-lamp')).body.stock, before);
  });

  it('POST /orders answers 422 with field errors for an invalid body', async () => {
    const res = await call('POST', '/orders', { customerName: '', items: [] });
    assert.equal(res.status, 422);
    assert.deepEqual(
      res.body.error.details.map((d) => d.field),
      ['customerName', 'items'],
    );
  });

  it('POST /orders answers 400 for malformed JSON and 415 for the wrong content type', async () => {
    const bad = await call('POST', '/orders', '{not json');
    assert.equal(bad.status, 400);
    assert.equal(bad.body.error.code, 'invalid_json');

    const wrongType = await call('POST', '/orders', 'customerName=x', {
      'Content-Type': 'text/plain',
    });
    assert.equal(wrongType.status, 415);
  });

  it('GET /orders/:id answers 404 for an unknown order', async () => {
    const res = await call('GET', '/orders/ord_0');
    assert.equal(res.status, 404);
    assert.equal(res.body.error.code, 'order_not_found');
  });

  it('answers 404 for unknown routes and 405 with Allow for a wrong method', async () => {
    const unknown = await call('GET', '/nowhere');
    assert.equal(unknown.status, 404);

    const wrongMethod = await call('GET', '/orders');
    assert.equal(wrongMethod.status, 405);
    assert.equal(wrongMethod.headers.get('allow'), 'POST');
  });

  it('logs one line per request with method, path and status', async () => {
    await call('GET', '/health');
    // The log line is written when the response finishes, which can be just
    // after the client has read it.
    await new Promise((resolve) => setImmediate(resolve));
    assert.match(logLines.at(-1), /^GET \/health 200 \d+\.\dms$/);
  });
});

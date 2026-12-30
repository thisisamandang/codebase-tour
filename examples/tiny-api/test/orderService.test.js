import assert from 'node:assert/strict';
import { describe, it, beforeEach } from 'node:test';
import { HttpError } from '../src/errors.js';
import { createRepository } from '../src/repository.js';
import { createOrderService } from '../src/services/orderService.js';

const SEED = {
  products: [
    { id: 'mug', name: 'Mug', priceCents: 1000, stock: 5 },
    { id: 'lamp', name: 'Lamp', priceCents: 5000, stock: 2 },
  ],
};

const fixedNow = () => new Date('2030-01-02T03:04:05.000Z');

function stockOf(repository, id) {
  return repository.getProduct(id).stock;
}

describe('orderService.placeOrder', () => {
  let repository;
  let service;

  beforeEach(() => {
    repository = createRepository(SEED);
    service = createOrderService({ repository, now: fixedNow });
  });

  it('stores a confirmed order with line totals and decrements stock', () => {
    const order = service.placeOrder({
      customerName: 'Test Customer',
      items: [
        { productId: 'mug', quantity: 3 },
        { productId: 'lamp', quantity: 1 },
      ],
    });

    assert.equal(order.id, 'ord_1001');
    assert.equal(order.status, 'confirmed');
    assert.equal(order.createdAt, '2030-01-02T03:04:05.000Z');
    assert.equal(order.totalCents, 3 * 1000 + 5000);
    assert.deepEqual(order.items[0], {
      productId: 'mug',
      name: 'Mug',
      quantity: 3,
      unitPriceCents: 1000,
      lineTotalCents: 3000,
    });
    assert.equal(stockOf(repository, 'mug'), 2);
    assert.equal(stockOf(repository, 'lamp'), 1);
    assert.deepEqual(service.getOrder(order.id), order);
  });

  it('accepts an order for exactly the remaining stock', () => {
    service.placeOrder({ customerName: 'A', items: [{ productId: 'lamp', quantity: 2 }] });
    assert.equal(stockOf(repository, 'lamp'), 0);
  });

  it('rejects with 409 when a line exceeds stock, and reports every shortage', () => {
    assert.throws(
      () =>
        service.placeOrder({
          customerName: 'A',
          items: [
            { productId: 'mug', quantity: 6 },
            { productId: 'lamp', quantity: 3 },
          ],
        }),
      (err) => {
        assert.ok(err instanceof HttpError);
        assert.equal(err.status, 409);
        assert.equal(err.code, 'out_of_stock');
        assert.deepEqual(err.details, [
          { productId: 'mug', requested: 6, available: 5 },
          { productId: 'lamp', requested: 3, available: 2 },
        ]);
        return true;
      },
    );
  });

  it('leaves stock untouched and creates no order when any line is short', () => {
    assert.throws(
      () =>
        service.placeOrder({
          customerName: 'A',
          items: [
            { productId: 'mug', quantity: 1 },
            { productId: 'lamp', quantity: 3 },
          ],
        }),
      { status: 409 },
    );
    assert.equal(stockOf(repository, 'mug'), 5);
    assert.equal(stockOf(repository, 'lamp'), 2);
    assert.equal(repository.getOrder('ord_1001'), null);
  });

  it('rejects an unknown product with 422', () => {
    assert.throws(
      () => service.placeOrder({ customerName: 'A', items: [{ productId: 'ghost', quantity: 1 }] }),
      { status: 422, code: 'unknown_product' },
    );
  });
});

describe('orderService.getOrder', () => {
  it('throws 404 for an order that does not exist', () => {
    const service = createOrderService({ repository: createRepository(SEED) });
    assert.throws(() => service.getOrder('ord_9999'), { status: 404, code: 'order_not_found' });
  });
});

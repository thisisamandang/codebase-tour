import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { createRepository } from '../src/repository.js';

const seed = () => ({ products: [{ id: 'mug', name: 'Mug', priceCents: 1000, stock: 3 }] });

describe('repository', () => {
  it('returns copies so callers cannot change stored products', () => {
    const repository = createRepository(seed());
    repository.getProduct('mug').stock = 999;
    assert.equal(repository.getProduct('mug').stock, 3);
  });

  it('does not share state with the seed object it was built from', () => {
    const data = seed();
    const repository = createRepository(data);
    repository.adjustStock('mug', -1);
    assert.equal(data.products[0].stock, 3);
  });

  it('refuses to let stock go negative', () => {
    const repository = createRepository(seed());
    assert.throws(
      () => repository.adjustStock('mug', -4),
      {
        message: 'Cannot adjust stock of mug by -4: only 3 in stock, so it would go negative',
      },
    );
    assert.equal(repository.getProduct('mug').stock, 3);
  });

  it('numbers orders sequentially', () => {
    const repository = createRepository(seed());
    const first = repository.insertOrder({ customerName: 'A', items: [] });
    const second = repository.insertOrder({ customerName: 'B', items: [] });
    assert.deepEqual([first.id, second.id], ['ord_1001', 'ord_1002']);
    assert.equal(repository.getOrder('ord_1002').customerName, 'B');
    assert.equal(repository.getOrder('ord_1'), null);
  });
});

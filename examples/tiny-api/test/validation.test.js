import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import { LIMITS, validateOrderInput } from '../src/validation.js';

function fieldsReportedFor(body) {
  try {
    validateOrderInput(body);
  } catch (err) {
    assert.equal(err.status, 422);
    assert.equal(err.code, 'validation_failed');
    return err.details.map((d) => d.field);
  }
  assert.fail('expected validation to fail');
}

describe('validateOrderInput', () => {
  it('returns a trimmed, normalised copy of a valid body', () => {
    const result = validateOrderInput({
      customerName: '  Test Customer ',
      items: [{ productId: 'enamel-mug', quantity: 2, note: 'ignored' }],
      extra: true,
    });
    assert.deepEqual(result, {
      customerName: 'Test Customer',
      items: [{ productId: 'enamel-mug', quantity: 2 }],
    });
  });

  it('rejects a body that is not an object', () => {
    assert.deepEqual(fieldsReportedFor(undefined), ['body']);
    assert.deepEqual(fieldsReportedFor([]), ['body']);
    assert.deepEqual(fieldsReportedFor('order'), ['body']);
  });

  it('requires a customer name and at least one item', () => {
    assert.deepEqual(fieldsReportedFor({ customerName: '   ', items: [] }), ['customerName', 'items']);
  });

  it('rejects a customer name that is too long', () => {
    const customerName = 'x'.repeat(LIMITS.maxCustomerNameLength + 1);
    assert.deepEqual(fieldsReportedFor({ customerName, items: [{ productId: 'a', quantity: 1 }] }), [
      'customerName',
    ]);
  });

  it('checks every item and names the failing field', () => {
    const fields = fieldsReportedFor({
      customerName: 'A',
      items: [
        { productId: 'Not A Slug', quantity: 1 },
        { productId: 'pencil-set', quantity: 0 },
        { productId: 'desk-lamp', quantity: 1.5 },
        { productId: 'notebook-a5', quantity: LIMITS.maxQuantity + 1 },
        'nope',
      ],
    });
    assert.deepEqual(fields, [
      'items[0].productId',
      'items[1].quantity',
      'items[2].quantity',
      'items[3].quantity',
      'items[4]',
    ]);
  });

  it('rejects the same product listed twice', () => {
    const fields = fieldsReportedFor({
      customerName: 'A',
      items: [
        { productId: 'enamel-mug', quantity: 1 },
        { productId: 'enamel-mug', quantity: 1 },
      ],
    });
    assert.deepEqual(fields, ['items[1].productId']);
  });
});

import { HttpError } from './errors.js';

export const LIMITS = { maxCustomerNameLength: 80, maxItems: 20, maxQuantity: 100 };

const PRODUCT_ID = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

function isPlainObject(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function invalid(problems) {
  return new HttpError(422, 'validation_failed', 'Request body failed validation', {
    details: problems,
  });
}

// Checks the shape of a POST /orders body and returns a clean copy of it.
// Whether the products exist or are in stock is the service's business.
export function validateOrderInput(body) {
  if (!isPlainObject(body)) {
    throw invalid([{ field: 'body', message: 'must be a JSON object' }]);
  }

  const problems = [];

  const customerName = typeof body.customerName === 'string' ? body.customerName.trim() : '';
  if (!customerName) {
    problems.push({ field: 'customerName', message: 'is required' });
  } else if (customerName.length > LIMITS.maxCustomerNameLength) {
    problems.push({
      field: 'customerName',
      message: `must be at most ${LIMITS.maxCustomerNameLength} characters`,
    });
  }

  const items = [];
  if (!Array.isArray(body.items) || body.items.length === 0) {
    problems.push({ field: 'items', message: 'must be a non-empty array' });
  } else if (body.items.length > LIMITS.maxItems) {
    problems.push({ field: 'items', message: `must have at most ${LIMITS.maxItems} entries` });
  } else {
    const seen = new Set();
    body.items.forEach((item, i) => {
      const at = `items[${i}]`;
      if (!isPlainObject(item)) {
        problems.push({ field: at, message: 'must be an object' });
        return;
      }
      if (typeof item.productId !== 'string' || !PRODUCT_ID.test(item.productId)) {
        problems.push({ field: `${at}.productId`, message: 'must be a product id such as "enamel-mug"' });
      } else if (seen.has(item.productId)) {
        problems.push({ field: `${at}.productId`, message: `"${item.productId}" is listed twice` });
      } else {
        seen.add(item.productId);
      }
      if (!Number.isInteger(item.quantity) || item.quantity < 1 || item.quantity > LIMITS.maxQuantity) {
        problems.push({
          field: `${at}.quantity`,
          message: `must be an integer from 1 to ${LIMITS.maxQuantity}`,
        });
      }
      items.push({ productId: item.productId, quantity: item.quantity });
    });
  }

  if (problems.length > 0) throw invalid(problems);
  return { customerName, items };
}

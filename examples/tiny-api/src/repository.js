import fs from 'node:fs';

export function loadSeed(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

// In-memory store for products and orders. Every method is synchronous and
// returns copies, so callers can never mutate stored records by accident and
// a check-then-write sequence in the service cannot be interleaved with
// another request.
export function createRepository(seed) {
  const products = new Map(seed.products.map((p) => [p.id, structuredClone(p)]));
  const orders = new Map();
  let lastOrderNumber = 1000;

  return {
    listProducts() {
      return [...products.values()].map((p) => ({ ...p }));
    },

    getProduct(id) {
      const product = products.get(id);
      return product ? { ...product } : null;
    },

    // delta is negative to take stock out and positive to put it back.
    adjustStock(id, delta) {
      const product = products.get(id);
      if (!product) throw new Error(`Cannot adjust stock of unknown product ${id}`);
      if (product.stock + delta < 0) {
        throw new Error(
          `Cannot adjust stock of ${id} by ${delta}: only ${product.stock} in stock, so it would go negative`,
        );
      }
      product.stock += delta;
      return { ...product };
    },

    insertOrder(order) {
      lastOrderNumber += 1;
      const stored = { ...structuredClone(order), id: `ord_${lastOrderNumber}` };
      orders.set(stored.id, stored);
      return structuredClone(stored);
    },

    getOrder(id) {
      const order = orders.get(id);
      return order ? structuredClone(order) : null;
    },
  };
}

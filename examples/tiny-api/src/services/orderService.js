import { HttpError } from '../errors.js';

export function createOrderService({ repository, now = () => new Date() }) {
  return {
    // Reserves stock for every line of the order, or for none of them.
    placeOrder({ customerName, items }) {
      const lines = items.map(({ productId, quantity }) => {
        const product = repository.getProduct(productId);
        if (!product) {
          throw new HttpError(422, 'unknown_product', `Unknown product: ${productId}`);
        }
        return { product, quantity };
      });

      const shortages = lines
        .filter(({ product, quantity }) => quantity > product.stock)
        .map(({ product, quantity }) => ({
          productId: product.id,
          requested: quantity,
          available: product.stock,
        }));
      if (shortages.length > 0) {
        throw new HttpError(409, 'out_of_stock', 'Not enough stock to fulfil this order', {
          details: shortages,
        });
      }

      // No await between the check above and the writes below, so no other
      // request can take the stock in the meantime.
      for (const { product, quantity } of lines) {
        repository.adjustStock(product.id, -quantity);
      }

      const orderItems = lines.map(({ product, quantity }) => ({
        productId: product.id,
        name: product.name,
        quantity,
        unitPriceCents: product.priceCents,
        lineTotalCents: product.priceCents * quantity,
      }));
      return repository.insertOrder({
        customerName,
        items: orderItems,
        totalCents: orderItems.reduce((sum, item) => sum + item.lineTotalCents, 0),
        status: 'confirmed',
        createdAt: now().toISOString(),
      });
    },

    getOrder(id) {
      const order = repository.getOrder(id);
      if (!order) throw new HttpError(404, 'order_not_found', `No order with id ${id}`);
      return order;
    },
  };
}

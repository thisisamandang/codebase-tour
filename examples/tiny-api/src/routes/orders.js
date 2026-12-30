import { validateOrderInput } from '../validation.js';

export function orderRoutes({ orderService }) {
  return {
    // POST /orders: validate the body, then let the service apply the stock rule.
    create(ctx) {
      const input = validateOrderInput(ctx.body);
      const order = orderService.placeOrder(input);
      return {
        status: 201,
        headers: { Location: `/orders/${order.id}` },
        body: order,
      };
    },

    get(ctx) {
      return { status: 200, body: orderService.getOrder(ctx.params.id) };
    },
  };
}

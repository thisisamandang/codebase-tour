import { orderRoutes } from './orders.js';
import { productRoutes } from './products.js';

export function registerRoutes(router, { repository, orderService }) {
  const products = productRoutes({ repository });
  const orders = orderRoutes({ orderService });

  router.get('/health', () => ({ status: 200, body: { status: 'ok' } }));
  router.get('/products', products.list);
  router.get('/products/:id', products.get);
  router.post('/orders', orders.create);
  router.get('/orders/:id', orders.get);
}

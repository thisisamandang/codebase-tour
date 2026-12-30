import { HttpError } from '../errors.js';

export function productRoutes({ repository }) {
  return {
    list() {
      return { status: 200, body: { products: repository.listProducts() } };
    },

    get(ctx) {
      const product = repository.getProduct(ctx.params.id);
      if (!product) {
        throw new HttpError(404, 'product_not_found', `No product with id ${ctx.params.id}`);
      }
      return { status: 200, body: product };
    },
  };
}

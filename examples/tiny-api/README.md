# tiny-api

A small order-taking REST API for an imaginary shop. Products have stock, and
placing an order reserves stock. It uses only Node built-ins (`node:http`,
`node:test`), so there is nothing to install. Needs Node 20 or newer.

## Run it

```sh
npm start                    # listens on PORT from .env, default 3000
PORT=3999 npm start          # an environment variable overrides .env
```

## Test it

```sh
npm test                     # node --test, runs everything in test/
```

## Endpoints

| Method | Path            | What it does                                              |
| ------ | --------------- | --------------------------------------------------------- |
| GET    | `/health`       | Liveness check                                            |
| GET    | `/products`     | List products with current stock                          |
| GET    | `/products/:id` | One product                                               |
| POST   | `/orders`       | Place an order: 201, 409 if out of stock, 422 if invalid  |
| GET    | `/orders/:id`   | Read an order back                                        |

```sh
curl -s -X POST localhost:3000/orders \
  -H 'Content-Type: application/json' \
  -d '{"customerName":"Test Customer","items":[{"productId":"enamel-mug","quantity":2}]}'
```

Errors are JSON: `{"error": {"code": "out_of_stock", "message": "...", "details": [...]}}`.

## Layout

```
src/server.js              starts node:http using config and the seed data
src/config.js              reads .env (real environment variables win)
src/app.js                 builds the request listener: context, middleware chain, JSON output
src/middleware.js          compose(), request logger, error handler, JSON body parser
src/router.js              method + path pattern router with :params, 404 and 405
src/routes/                route handlers (health, products, orders)
src/validation.js          shape checks for the POST /orders body
src/services/orderService.js   the business rule: all lines in stock or no order
src/repository.js          in-memory store seeded from data/seed.json
test/                      node:test suites, including HTTP round-trips on port 0
```

A request to `POST /orders` goes: router, JSON body parser, `validateOrderInput`,
`orderService.placeOrder` (checks stock, decrements it), repository, 201 response.

Data lives in memory and is reset from `data/seed.json` on every start.

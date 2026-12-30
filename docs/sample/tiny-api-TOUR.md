# tiny-api: a code tour

_Sample output of codebase-tour run on `examples/tiny-api`. File links point into that example._

tiny-api is a small order-taking REST API for an imaginary shop: products have stock, and placing an order reserves that stock all-or-nothing. It is built only on Node built-ins (node:http, node:test) with an in-memory store. This is the text version of tour.mp4 (1:02); headings match chapters.txt.

## The shop API and its parts

The tour follows one request: someone orders two enamel mugs, using the README's own example body ([README.md:30-34](../../examples/tiny-api/README.md#L30-L34)). The service takes shop orders and reserves stock, all or nothing ([src/services/orderService.js:3-48](../../examples/tiny-api/src/services/orderService.js#L3-L48)), and it starts from a plain Node HTTP server ([src/server.js:6-14](../../examples/tiny-api/src/server.js#L6-L14)).

There are six parts. Startup and config loads settings (real environment variables win over the `.env` file) and seeds an in-memory store ([src/server.js:6-14](../../examples/tiny-api/src/server.js#L6-L14), [src/config.js:43-50](../../examples/tiny-api/src/config.js#L43-L50), [src/repository.js:11-51](../../examples/tiny-api/src/repository.js#L11-L51), [data/seed.json:1-10](../../examples/tiny-api/data/seed.json#L1-L10)). Each request then drops through the request pipeline ([src/app.js:32-48](../../examples/tiny-api/src/app.js#L32-L48)), the router and routes ([src/router.js:41-68](../../examples/tiny-api/src/router.js#L41-L68), [src/routes/index.js:4-13](../../examples/tiny-api/src/routes/index.js#L4-L13), [src/routes/orders.js:3-20](../../examples/tiny-api/src/routes/orders.js#L3-L20), [src/routes/products.js:3-17](../../examples/tiny-api/src/routes/products.js#L3-L17)), validation and errors ([src/validation.js:19-68](../../examples/tiny-api/src/validation.js#L19-L68), [src/errors.js:3-12](../../examples/tiny-api/src/errors.js#L3-L12)) and the order rules ([src/services/orderService.js:3-48](../../examples/tiny-api/src/services/orderService.js#L3-L48)).

## Placing an order: POST /orders

The request enters the pipeline first, which builds a context and runs a composed middleware chain ([src/app.js:37-47](../../examples/tiny-api/src/app.js#L37-L47)). One surprise: the JSON body parser runs before the router, so the body is read and checked before any route is matched, although the README describes the order the other way round ([README.md:53-54](../../examples/tiny-api/README.md#L53-L54), [src/middleware.js:73-91](../../examples/tiny-api/src/middleware.js#L73-L91)).

[src/app.js:37-42](../../examples/tiny-api/src/app.js#L37-L42)
```js
  const handle = compose([
    requestLogger(log),
    errorHandler(log),
    parseJsonBody(),
    router.middleware(),
  ]);
```

The router hands the request to the orders handler registered for POST /orders ([src/router.js:53-59](../../examples/tiny-api/src/router.js#L53-L59), [src/routes/index.js:11](../../examples/tiny-api/src/routes/index.js#L11)). That handler validates the body first; a bad body stops here with a 422 and field details ([src/routes/orders.js:6-8](../../examples/tiny-api/src/routes/orders.js#L6-L8), [src/validation.js:66-67](../../examples/tiny-api/src/validation.js#L66-L67)).

[src/routes/orders.js:6-14](../../examples/tiny-api/src/routes/orders.js#L6-L14)
```js
    create(ctx) {
      const input = validateOrderInput(ctx.body);
      const order = orderService.placeOrder(input);
      return {
        status: 201,
        headers: { Location: `/orders/${order.id}` },
        body: order,
      };
    },
```

The order rules are the gatekeeper: they look up every product and collect shortages, and any shortage refuses the whole order with 409 before anything changes ([src/services/orderService.js:7-26](../../examples/tiny-api/src/services/orderService.js#L7-L26)). Two mugs against a seeded stock of 25 passes ([data/seed.json:3](../../examples/tiny-api/data/seed.json#L3)).

[src/services/orderService.js:22-26](../../examples/tiny-api/src/services/orderService.js#L22-L26)
```js
      if (shortages.length > 0) {
        throw new HttpError(409, 'out_of_stock', 'Not enough stock to fulfil this order', {
          details: shortages,
        });
      }
```

## Stock, reply and first files

Right after the check, stock drops from 25 to 23 ([src/services/orderService.js:28-32](../../examples/tiny-api/src/services/orderService.js#L28-L32), [src/repository.js:27-37](../../examples/tiny-api/src/repository.js#L27-L37), [data/seed.json:3](../../examples/tiny-api/data/seed.json#L3)). Nothing awaits between the check and the write, and the store is fully synchronous; that is the only lock ([src/repository.js:7-10](../../examples/tiny-api/src/repository.js#L7-L10)).

[src/services/orderService.js:28-32](../../examples/tiny-api/src/services/orderService.js#L28-L32)
```js
      // No await between the check above and the writes below, so no other
      // request can take the stock in the meantime.
      for (const { product, quantity } of lines) {
        repository.adjustStock(product.id, -quantity);
      }
```

The store files the order with its line totals and assigns the next id, ord_1001 on a fresh start ([src/services/orderService.js:34-47](../../examples/tiny-api/src/services/orderService.js#L34-L47), [src/repository.js:39-44](../../examples/tiny-api/src/repository.js#L39-L44), [src/repository.js:14](../../examples/tiny-api/src/repository.js#L14)). The answer climbs back up as 201 with `Location: /orders/ord_1001`, status confirmed and totalCents 2800 ([src/routes/orders.js:9-13](../../examples/tiny-api/src/routes/orders.js#L9-L13), [src/services/orderService.js:39-45](../../examples/tiny-api/src/services/orderService.js#L39-L45), [src/repository.js:40-41](../../examples/tiny-api/src/repository.js#L40-L41)), and the listener writes it as JSON ([src/app.js:21-29](../../examples/tiny-api/src/app.js#L21-L29)).

Start it with `npm start` and run the tests with `npm test` ([package.json:10-12](../../examples/tiny-api/package.json#L10-L12)). Then read, in this order:

1. [src/app.js](../../examples/tiny-api/src/app.js#L32-L48): it wires every layer together and fixes the middleware order, so read it first to see how a request flows.
2. [src/routes/index.js](../../examples/tiny-api/src/routes/index.js#L4-L13): every endpoint is registered here in five lines; add a new endpoint here.
3. [src/services/orderService.js](../../examples/tiny-api/src/services/orderService.js#L3-L48): the one business rule lives here; change stock or pricing behaviour here, not in the routes.

## Left out

- .env: never read; configuration is described from src/config.js
- test/: node:test suites; only test/api.test.js was read, for expected behaviour
- GET /products, GET /products/:id, GET /orders/:id and /health handlers: not on the trace
- src/middleware.js requestLogger: logging only, not on the trace
- Surprise not shown in the video: everything lives in memory, so stock resets from data/seed.json and order ids restart at ord_1001 on every start ([src/repository.js:12-14](../../examples/tiny-api/src/repository.js#L12-L14), [README.md:56](../../examples/tiny-api/README.md#L56))
- Surprise not shown in the video: an admin token setting is loaded from the environment but only reported as set or not set at startup; no route checks it ([src/config.js:47](../../examples/tiny-api/src/config.js#L47), [src/server.js:12-13](../../examples/tiny-api/src/server.js#L12-L13))
- start_here file not shown in the video: src/services/orderService.js (listed above)

## Placeholders used

None. The customer name "Test Customer" is the README's own placeholder, not a real person.

import { compose, errorHandler, parseJsonBody, requestLogger } from './middleware.js';
import { createOrderService } from './services/orderService.js';
import { registerRoutes } from './routes/index.js';
import { Router } from './router.js';

function createContext(req, res) {
  const url = new URL(req.url, 'http://localhost');
  const path = url.pathname.length > 1 ? url.pathname.replace(/\/+$/, '') : url.pathname;
  return {
    req,
    res,
    method: req.method,
    path,
    query: url.searchParams,
    params: {},
    body: undefined,
    response: undefined,
  };
}

function sendJson(res, { status, headers = {}, body }) {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Content-Length': Buffer.byteLength(payload),
    ...headers,
  });
  res.end(payload);
}

// Wires the layers together and returns a function suitable for http.createServer.
export function createApp({ repository, log = console.log, now }) {
  const orderService = createOrderService({ repository, now });
  const router = new Router();
  registerRoutes(router, { repository, orderService });

  const handle = compose([
    requestLogger(log),
    errorHandler(log),
    parseJsonBody(),
    router.middleware(),
  ]);

  return async function listener(req, res) {
    try {
      const ctx = createContext(req, res);
      await handle(ctx);
      sendJson(res, ctx.response);
    } catch (err) {
      // Reaching here means a bug in the middleware itself (or a bad URL).
      log(`request failed outside the error handler: ${err.stack ?? err}`);
      if (!res.headersSent) {
        sendJson(res, {
          status: 500,
          body: { error: { code: 'internal_error', message: 'Internal server error' } },
        });
      } else {
        res.destroy();
      }
    }
  };
}

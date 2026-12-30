import { HttpError } from './errors.js';

const BODY_METHODS = new Set(['POST', 'PUT', 'PATCH']);
const MAX_BODY_BYTES = 100 * 1024;

// Koa-style composition: each middleware gets (ctx, next) and decides when
// to hand control to the rest of the chain.
export function compose(middlewares) {
  return function run(ctx) {
    let last = -1;
    function dispatch(i) {
      if (i <= last) return Promise.reject(new Error('next() called more than once'));
      last = i;
      const fn = middlewares[i];
      if (!fn) return Promise.resolve();
      try {
        return Promise.resolve(fn(ctx, () => dispatch(i + 1)));
      } catch (err) {
        return Promise.reject(err);
      }
    }
    return dispatch(0);
  };
}

export function requestLogger(log) {
  return async (ctx, next) => {
    const started = process.hrtime.bigint();
    ctx.res.on('finish', () => {
      const ms = Number(process.hrtime.bigint() - started) / 1e6;
      log(`${ctx.method} ${ctx.path} ${ctx.res.statusCode} ${ms.toFixed(1)}ms`);
    });
    await next();
  };
}

// Turns anything thrown further down the chain into a JSON error response.
export function errorHandler(log) {
  return async (ctx, next) => {
    try {
      await next();
    } catch (err) {
      if (err instanceof HttpError) {
        const error = { code: err.code, message: err.message };
        if (err.details !== undefined) error.details = err.details;
        ctx.response = { status: err.status, headers: err.headers, body: { error } };
        return;
      }
      log(`unhandled error on ${ctx.method} ${ctx.path}: ${err.stack ?? err}`);
      ctx.response = {
        status: 500,
        body: { error: { code: 'internal_error', message: 'Internal server error' } },
      };
    }
  };
}

async function readBody(req, maxBytes) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > maxBytes) {
      throw new HttpError(413, 'payload_too_large', `Request body is larger than ${maxBytes} bytes`);
    }
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString('utf8');
}

// Reads the body of POST/PUT/PATCH requests and exposes it as ctx.body.
// An empty body leaves ctx.body undefined; validation decides if that is ok.
export function parseJsonBody({ maxBytes = MAX_BODY_BYTES } = {}) {
  return async (ctx, next) => {
    if (BODY_METHODS.has(ctx.method)) {
      const raw = await readBody(ctx.req, maxBytes);
      if (raw.trim() !== '') {
        const type = ctx.req.headers['content-type'] ?? '';
        if (!type.toLowerCase().startsWith('application/json')) {
          throw new HttpError(415, 'unsupported_media_type', 'Content-Type must be application/json');
        }
        try {
          ctx.body = JSON.parse(raw);
        } catch {
          throw new HttpError(400, 'invalid_json', 'Request body is not valid JSON');
        }
      }
    }
    await next();
  };
}

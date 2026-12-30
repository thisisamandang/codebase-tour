import { HttpError } from './errors.js';

// "/products/:id" becomes a matcher that returns { id: "..." } or null.
function compilePattern(pattern) {
  const parts = pattern.split('/').filter(Boolean);
  return (path) => {
    const segments = path.split('/').filter(Boolean);
    if (segments.length !== parts.length) return null;
    const params = {};
    for (let i = 0; i < parts.length; i++) {
      if (parts[i].startsWith(':')) {
        try {
          params[parts[i].slice(1)] = decodeURIComponent(segments[i]);
        } catch {
          throw new HttpError(400, 'bad_path', 'Path contains an invalid escape sequence');
        }
      } else if (parts[i] !== segments[i]) {
        return null;
      }
    }
    return params;
  };
}

export class Router {
  #routes = [];

  add(method, pattern, handler) {
    this.#routes.push({ method, handler, match: compilePattern(pattern) });
  }

  get(pattern, handler) {
    this.add('GET', pattern, handler);
  }

  post(pattern, handler) {
    this.add('POST', pattern, handler);
  }

  // Finds the handler for a request, or the methods that would have worked.
  resolve(method, path) {
    const allowed = [];
    for (const route of this.#routes) {
      const params = route.match(path);
      if (!params) continue;
      if (route.method === method) return { handler: route.handler, params };
      allowed.push(route.method);
    }
    return { allowed };
  }

  // Terminal middleware: runs the matching handler and stores its response.
  middleware() {
    return async (ctx) => {
      const { handler, params, allowed } = this.resolve(ctx.method, ctx.path);
      if (handler) {
        ctx.params = params;
        ctx.response = await handler(ctx);
        return;
      }
      if (allowed.length > 0) {
        throw new HttpError(405, 'method_not_allowed', `${ctx.method} is not allowed on ${ctx.path}`, {
          headers: { Allow: allowed.join(', ') },
        });
      }
      throw new HttpError(404, 'route_not_found', `No route for ${ctx.method} ${ctx.path}`);
    };
  }
}

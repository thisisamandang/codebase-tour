// An error that carries the HTTP response it should become. Anything else
// that reaches the error middleware is treated as a bug and reported as a 500.
export class HttpError extends Error {
  constructor(status, code, message, { details, headers } = {}) {
    super(message);
    this.name = 'HttpError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.headers = headers;
  }
}

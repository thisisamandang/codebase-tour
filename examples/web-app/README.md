# Pollbox

A small web app: create a poll, vote on it, and watch the result bars update. The backend is
Python (standard library only: `http.server` and `sqlite3`). The frontend is vanilla JavaScript
served as static files, with no build step and no dependencies.

## Run it

```sh
python3 server/app.py          # http://127.0.0.1:8000
PORT=8999 python3 server/app.py
```

Needs Python 3.9 or newer. The SQLite file `server/pollbox.db` is created on first run. Set
`POLLBOX_DB` to put it somewhere else, `PORT` / `HOST` to change where it listens.

## Test it

```sh
python3 -m unittest discover -s tests   # backend: database, handlers, routes, real HTTP round trips
npm test                                # frontend: render, store, state and view-patching logic (runs `node --test`)
```

The frontend tests need Node 20 or newer but no `npm install`; `npm test` is just a shortcut for
`node --test`.

## Layout

```
server/
  app.py         HTTP server: static files from web/, /api/* to the route table, JSON errors
  routes.py      dispatch table: (method, path pattern) -> handler
  handlers.py    one function per endpoint; voting rules live here
  models.py      Poll / Option dataclasses and request validation
  db.py          SQLite schema and queries
  errors.py      ApiError (status + message)
  http_types.py  Request / Response values passed to handlers
web/
  index.html     page shell
  styles.css
  js/main.js     wires DOM events to the API and the store
  js/api.js      fetch client for /api
  js/store.js    tiny state store with subscribe
  js/render.js   pure functions that return HTML strings
  js/poll-state.js  pure helpers: fold a returned poll into state, drop stale refreshes
  js/view.js     DOM updates: patch bars in place (so they animate), keep focus on redraw
tests/           unittest (Python) and node:test (JavaScript)
```

## API

| Method and path               | Purpose                                                  |
| ----------------------------- | -------------------------------------------------------- |
| `GET /api/polls`              | newest polls with vote totals                            |
| `POST /api/polls`             | create a poll: `{"question": "...", "options": ["a","b"]}` |
| `GET /api/polls/<id>`         | one poll with per-option votes                           |
| `POST /api/polls/<id>/votes`  | vote: `{"option_id": 3}`; returns the updated poll       |

A voter is identified by a `voter` cookie issued on their first vote. Voting twice in the same
poll from the same browser returns `409`. Errors are JSON: `{"error": "message"}`.

# URL shortener

A small API for learning how Redis is used in real backends. PostgreSQL stores
the links permanently, and Redis is the fast layer in front of it.

Built with Python 3.12, Flask, Redis 7, PostgreSQL 16 and pytest.

## Run it

You need [Docker](https://www.docker.com/) and [uv](https://docs.astral.sh/uv/).

```bash
docker compose up -d
uv run flask --app app run --debug --port 5001
```

The `links` table is created automatically when the server starts.

Docker also runs a `worker`. Every minute it moves click counts from Redis to
Postgres, and deletes links that expired more than 30 days ago. It uses a copy of
the code, so rebuild it after changing the app:

```bash
docker compose up -d --build
```

## Settings

Set these as environment variables. The defaults work with `docker compose`.

| Name | Default | What it is |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379/0` | Where Redis is |
| `DATABASE_URL` | the `shortener` database on `localhost:5432` | Where Postgres is |
| `DATABASE_POOL_SIZE` | `10` | Most Postgres connections per server process |

Postgres allows 100 connections by default, so keep processes × pool size below that.

## Endpoints

| Request | What it does |
|---|---|
| `GET /health` | Shows whether Redis and Postgres are reachable |
| `POST /links` | Creates a short link |
| `GET /<code>` | Redirects to the URL. `X-Cache` is `HIT` or `MISS` |
| `GET /links/<code>/stats` | Shows the link's details and clicks |
| `DELETE /links/<code>` | Deletes the link |
| `GET /leaderboard` | Shows the 10 most clicked links |

Create a link. `expires_in` is in seconds and is optional:

```bash
curl -X POST localhost:5001/links \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "expires_in": 86400}'
```

Move click counts from Redis to Postgres now, without waiting for the worker:

```bash
uv run flask --app app flush-clicks
```

This also updates the leaderboard and trims it to the top 1,000 links.

Delete long-expired links now. Until a link is deleted, you can still see its stats:

```bash
uv run flask --app app delete-expired
```

## How Redis is used

| Pattern | Keys | Commands | Code |
|---|---|---|---|
| Cache-aside with expiry | `link:<code>` | `GET`, `SET PX` | `find_url`, `save_url` |
| Cache invalidation | `link:<code>` | `DEL` | `forget_links` |
| Atomic counters | `clicks:<code>` | `INCRBY`, `GETDEL` | `save_clicks`, `take_clicks` |
| Lua scripts | `deleted:<code>` | `EVALSHA` | `save_url`, `save_clicks` |
| Sorted set | `leaderboard` | `ZINCRBY`, `ZRANGE` | `save_clicks`, `top_links` |

All of this is in `app/cache.py`.

- **Eviction:** Redis is limited to 100 MB with `volatile-lru`, so it removes old
  cached links but never click counts.
- **Clicks:** each server process adds them up in memory and sends them to Redis once
  a second (`app/click_buffer.py`). Stats can be a second behind, and a crash can
  lose up to a second of clicks.
- **Unknown codes:** Redis remembers for 1 minute that a code does not exist, as an
  empty `link:<code>`, so repeated bad requests don't reach Postgres.
- **Popular links:** when one leaves the cache, visits that arrive together share
  one Postgres lookup per server process (`app/shared_calls.py`).
- **Redis is down:** links can still be created and opened, using Postgres. Clicks
  are not counted, and routes that need Redis return 503. `/health` stays 200 but
  says `degraded`. After a failure the app skips Redis for 5 seconds, so requests
  don't all wait for it (`app/circuit_breaker.py`).

- **Postgres is down or too busy:** cached links still open, and requests
  that need Postgres return 503.

## Tests

```bash
uv run pytest
```

Redis and Postgres must be running. Tests use their own databases (`shortener_test`
in Postgres and number 15 in Redis), so they never touch your links.

## Not included

There are no user accounts, so anyone who knows a code can delete that link. Run
this on your own computer, not on a public server.

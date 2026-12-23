# Deployment

## Local stack

Follow the [Compose quickstart](../README.md#start-with-docker-compose) and use [.env.example](../.env.example) for settings. The `db` and `redis` services use the internal Compose network. The one-shot `migrate` service upgrades PostgreSQL and loads the starter catalog. The `api` service starts after migration succeeds and Redis is healthy. Its loopback port defaults to 8000 and can be set with `TRAIL_API_PORT`.

Use `docker compose ps -a` to check the migration and API status, and `docker compose logs migrate api` to inspect startup failures. The named database volume survives `docker compose down`. Use the database password already configured for that volume when restarting the stack.

For local account email with Compose, set `TRAIL_AUTH_EMAIL_MODE=capture` and start with `docker compose --profile mail up --build --wait`. The local inbox listens on port 8025. Native capture uses `TRAIL_AUTH_SMTP_HOST=127.0.0.1` and needs a mail sink reachable on the configured SMTP port, which defaults to 1025. The Compose mail profile exposes the inbox UI to the host and keeps its SMTP port on the Compose network.

## Runtime configuration

- Run `python -m alembic upgrade head` against the target PostgreSQL/PostGIS database before starting API workers. See the [database schema](DATABASE_SCHEMA.md) for revision contents.
- Set `TRAIL_DATABASE_URL`, `TRAIL_REDIS_URL`, `TRAIL_ENVIRONMENT=production`, and `TRAIL_AUTH_ALLOWED_ORIGINS` in the runtime environment. The origin list is a JSON array of exact HTTPS origins, including any nondefault port. Serve account traffic over HTTPS. See the [browser request contract](API_REFERENCE.md#accounts).
- To send account email, set `TRAIL_AUTH_EMAIL_MODE=smtp`, `TRAIL_AUTH_EMAIL_FROM`, `TRAIL_AUTH_WEB_ORIGIN`, and `TRAIL_AUTH_SMTP_HOST`. The web origin must be in the allowlist. SMTP uses STARTTLS and defaults to port 587. Set both SMTP credential variables when the relay requires authentication.
- Check `GET /health` for process liveness and `GET /ready` for database and configured Redis readiness. Use `X-Request-ID` to correlate a response with structured request logs.

## AWS target

Session 5 plans S3 and CloudFront for React, ECS Fargate for the API, RDS PostgreSQL with PostGIS, ElastiCache for Redis, Secrets Manager for credentials, and CloudWatch for logs. See the [development plan](DEVELOPMENT_PLAN.md).

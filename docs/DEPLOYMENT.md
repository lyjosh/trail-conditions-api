# Deployment

## Local production build

Place the API and web checkouts side by side. Set `TRAIL_COMPOSE_DB_PASSWORD` in the API `.env` using the [configuration example](../.env.example). Use the existing password when reusing an initialized volume. From the web checkout run the production build overlay.

```sh
docker compose -f compose.yaml -f compose.production.yaml config --quiet
docker compose -f compose.yaml -f compose.production.yaml up --build --wait
curl --fail http://127.0.0.1:5173/healthz
curl --fail http://127.0.0.1:5173/api/ready
```

The web production target serves compiled assets from an unprivileged NGINX process on container port 8080. It rewrites browser routes to `index.html` and proxies `/api/` to `TRAIL_PROXY_UPSTREAM`, which defaults to `http://api:8000`. Build-time `VITE_*` values are public and belong in the build stage only. The API image runs as UID 10001 on container port 8000. The Compose migration service upgrades and seeds PostGIS before the API starts. Plain HTTP on loopback uses development account settings. Production sessions require HTTPS. [Docker Compose override reference](https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/)

Use `docker compose ps -a` and `docker compose logs migrate api` to diagnose boot failures. The named PostgreSQL volume survives ordinary `docker compose down`. For local email, set `TRAIL_AUTH_EMAIL_MODE=capture` and add `--profile mail` to the development Compose launch. Mailpit exposes its browser inbox on port 8025.

## AWS target

Use one public HTTPS hostname for Trailmark. Route static traffic from CloudFront to a private S3 bucket and route API traffic to an HTTPS Application Load Balancer (ALB) in front of the ECS Fargate service. Put PostgreSQL and the cache in private subnets.

| Component | Configuration |
| --- | --- |
| S3 and CloudFront | Build with `VITE_API_BASE=/api`, then publish the web `dist/` directory. Block public S3 access and use Origin Access Control with a bucket permission scoped to the distribution. Cache hashed assets for a year. Use a short lifetime or revalidation for `index.html`. Rewrite the browser paths defined by React Router to `/index.html` on the S3 behavior and let missing assets return an error. |
| API behavior | Configure `/api/*` to use the ALB origin with caching disabled and all API methods enabled. Forward query strings, `Origin`, `Content-Type`, `Accept`, `X-CSRF-Protection` and the `__Host-trail_session` cookie. Use a viewer-request function on this behavior to remove the leading `/api` from the origin URI without changing the query string. Keep the SPA rewrite scoped to the S3 behavior. Verify that `Set-Cookie`, `Retry-After` and `X-Request-ID` reach the browser. |
| ECS Fargate | Build the API image and publish it to ECR. Pin the tested image digest in the task definition. Point the ALB target group to port 8000 and health path `/ready`. Set the task to use `/health` for liveness. Restrict task ingress to the ALB. Use a CloudFront VPC origin with a private ALB where supported, or restrict a public ALB to approved CloudFront-origin traffic. Allow outbound HTTPS to the weather services and SMTP to the configured relay. |
| HTTPS and DNS | Issue the CloudFront certificate in `us-east-1` and the ALB origin certificate in the ALB region. Use origin HTTPS and a domain the origin certificate covers. Redirect viewer HTTP to HTTPS and set an alias to CloudFront. Set the API browser origin allowlist to the exact public HTTPS web origin. |
| RDS PostgreSQL | Use a PostgreSQL engine version with supported PostGIS. Have the provisioning role enable PostGIS in the application database before running migrations. Use a migration role for DDL and a separate runtime role with required table and schema access. Configure encrypted storage, automated backups and TLS with server verification and the RDS CA bundle. |
| ElastiCache | Choose a Redis-compatible node-based deployment with cluster mode disabled and TLS. The app uses a single `rediss://` URL backed by a primary endpoint and a compatible credential. Permit connections only from the API tasks. It uses Redis for caches and distributed rate limits. Treat cache data as disposable. |
| Secrets Manager | Inject `TRAIL_DATABASE_URL`, `TRAIL_REDIS_URL` and any relay credentials using task definition `secrets`. Grant the execution role access to the relevant secrets and keys. Roll tasks after rotation so they pick up new values. Use separate URLs for the runtime and migration roles. |
| CloudWatch | Set the task log driver to `awslogs` with an explicit group, region, retention and stream prefix. Use the JSON events documented in [operations](OPERATIONS.md). Include ALB readiness, target 5xx, request latency, provider degradation and 429 counts in deployment checks. |

[CloudFront origin access](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html) · [CloudFront cache policies](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/using-managed-cache-policies.html) · [CloudFront request rewrites](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/functions-event-structure.html) · [ACM region requirements](https://docs.aws.amazon.com/acm/latest/userguide/acm-overview.html)

[RDS PostGIS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.PostGIS.html) · [ElastiCache TLS](https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/in-transit-encryption.html) · [ECS secrets](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/secrets-envvar-secrets-manager.html) · [CloudWatch logging](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/using_awslogs.html)

## Runtime settings and rollout

1. Set `TRAIL_ENVIRONMENT=production`, `TRAIL_AUTH_ALLOWED_ORIGINS` to a JSON array of exact HTTPS origins, and `TRAIL_NWS_USER_AGENT` to an operational contact. For verified email delivery set `TRAIL_AUTH_EMAIL_MODE=smtp`, `TRAIL_AUTH_WEB_ORIGIN`, sender, and the relay settings. Provide a STARTTLS relay and confirm delivered links use the public host. See [environment examples](../.env.example).
2. Take a database snapshot and confirm automated backup retention and the expected restore point. Run an ECS one-off task with the release image and migration credentials. Run `python -m alembic upgrade head`, verify `python -m alembic current` reports head, and seed the starter catalog as appropriate. Confirm PostGIS and table readiness before updating the service.
3. Shift traffic to the release, then smoke test public search, map route and elevation, registration, login, a protected trip and its checklist. Verify privacy across two disposable users and check the actual secure cookie attributes and origin. Validate provider access, trusted client-IP handling at the real proxy, and 429 behavior. Scope forwarded-header trust to the load balancer path before relying on IP-based limits.
4. Roll back the ECS task to the prior tested image and the frontend to its prior entry point while compatible assets remain available. Invalidate the HTML entry point if needed. Retain database revisions that remain compatible with the prior API. For incompatible schema failures, restore to a separate RDS instance and verify its contents before cutover. Alembic downgrade from `0005` drops plans and checklists, so use a tested restore procedure when those records must survive. [RDS point-in-time restore](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)

Review deployment in a staging environment before a public rollout. Record image digests, migration revision and release checks. Terraform or CDK can capture the network, IAM, storage, certificates and task definitions after the configuration has been reviewed. The deployment architecture is documented here for future provisioning.

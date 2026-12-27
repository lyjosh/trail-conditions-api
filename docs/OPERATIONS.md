# Operating Trailmark

Use `GET /health` for process liveness and `GET /ready` for load balancer readiness. Ready requires the catalog, account and planner tables and a successful ping from configured Redis. External weather and land-manager services can fail independently. Watch provider outcomes separately from readiness.

The API writes JSON to stderr. Ship these logs to the container log driver or CloudWatch Logs. Keep Uvicorn access logs disabled. Use the response's `X-Request-ID` to match a request to its `request.completed` event and any dependency events. The API generates this ID. Event fields use route templates and bounded status values.

| Signal | Fields and interpretation |
| --- | --- |
| Request count and latency | Use `request.completed` with `method`, `route`, `status` and `duration_ms`. Track counts and p50/p95 by route. Group 429s separately from failures. A null route can indicate a framework rejection or unmatched path. |
| Dependency readiness | Use `readiness.checked` with `database`, `redis`, and `status`. Repeated unavailable results from the same task indicate a database, cache or migration problem. |
| Trip condition availability | Use `trip_conditions.degraded` with `forecast_status` and the weather and access availability fields. Interpret out-of-range forecast separately from provider failures. |
| Application failures | Check 5xx request counts and `exception_type` when present. Correlate with dependency events or reproduce locally using sanitized inputs. |

Build dashboards around bounded fields such as route template and status category. Use request IDs for individual searches. Exclude raw paths, private trip IDs, account identifiers, tokens, headers and bodies from log pipelines. Retain logs for the operational window your deployment requires. Configure alerts after measuring ordinary traffic and provider variability.

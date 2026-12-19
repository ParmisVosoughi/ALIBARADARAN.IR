# Deployment Runbook

## Preconditions

- Linux host or managed container platform with Docker Compose support.
- DNS record for the service domain.
- TLS termination through Caddy, a load balancer, or managed ingress.
- Managed PostgreSQL or the included PostgreSQL service with encrypted storage.
- Secrets supplied outside Git: Django key, database credentials, backup passphrase, trusted origins.

## Procedure

```bash
cp .env.example .env
# edit all production values
docker compose build --pull
docker compose run --rm web python manage.py check --deploy
docker compose run --rm web python manage.py migrate --noinput
docker compose up -d
docker compose ps
curl --fail https://your-domain.example/health
```

Do not set `DEMO_SEED=1` in production. Do not expose PostgreSQL publicly. Set secure cookies, HSTS after HTTPS is confirmed, exact allowed hosts/trusted origins, and `POSTGRES_SSLMODE=require` for a managed remote database.

Set `TRUST_PROXY_HEADERS=1` only when all application traffic is forced through a trusted proxy that overwrites forwarding headers. Keep it `0` when Django is directly reachable. The default file-backed cache shares login/API throttle state across Gunicorn workers in one container; multi-replica deployments must replace it with an institutionally managed shared cache or enforce equivalent rate limits at the trusted ingress.

## Release gate

- CI green, including PostgreSQL migration replay and browser regression.
- `python manage.py check --deploy` has no unresolved warning.
- Watcher has zero Critical/High code findings.
- Backup exists and a restore drill has succeeded in a separate environment.
- Institutional retention, privacy notice, incident response, and authorized-user list are approved.

## Rollback

1. Stop new traffic or put the service in maintenance mode.
2. Retain current logs and create a pre-rollback encrypted backup.
3. Roll back application image to the last known-good immutable tag.
4. Database rollback must use a reviewed reverse migration or verified backup restore; never manually edit psychological records.
5. Run health, RBAC, student-denial, scoring, and frontend regression checks before restoring traffic.

# Dokploy Skill for OpenClaw

This skill package is generated from the Dokploy OpenAPI document and is designed to be modular for OpenClaw workflows.

## API snapshot

- Source version: `v0.28.6`
- OpenAPI version: `3.1.0`
- Base server: `https://dokploy.achals.me/api`
- Endpoint count: `454`
- Module count: `44`
- Playbooks: `5`

## How to use this skill in OpenClaw

- Start from `SKILL.md` for behavior and routing rules.
- Treat `modules/_index.md` as the endpoint routing map.
- Pick the domain module that matches the task (for example `modules/application.md`).
- Use operation IDs as stable references for planning and API invocation.
- Send JWT bearer token in the `Authorization` header for protected routes.

## Request conventions

- Endpoint style follows tRPC-like names, for example `/application.create`.
- Most endpoints use `POST` with `application/json`.
- Validate required fields from the module docs before calling an endpoint.
- Prefer idempotent update/delete ordering in automation: read -> validate -> mutate.

## Modules

- `settings`: 49 endpoints ([module](modules/settings.md))
- `notification`: 38 endpoints ([module](modules/notification.md))
- `application`: 29 endpoints ([module](modules/application.md))
- `compose`: 28 endpoints ([module](modules/compose.md))
- `user`: 19 endpoints ([module](modules/user.md))
- `server`: 16 endpoints ([module](modules/server.md))
- `mariadb`: 14 endpoints ([module](modules/mariadb.md))
- `mongo`: 14 endpoints ([module](modules/mongo.md))
- `mysql`: 14 endpoints ([module](modules/mysql.md))
- `postgres`: 14 endpoints ([module](modules/postgres.md))
- `redis`: 14 endpoints ([module](modules/redis.md))
- `patch`: 12 endpoints ([module](modules/patch.md))
- `backup`: 11 endpoints ([module](modules/backup.md))
- `organization`: 10 endpoints ([module](modules/organization.md))
- `sso`: 10 endpoints ([module](modules/sso.md))
- `ai`: 9 endpoints ([module](modules/ai.md))
- `domain`: 9 endpoints ([module](modules/domain.md))
- `deployment`: 8 endpoints ([module](modules/deployment.md))
- `gitea`: 8 endpoints ([module](modules/gitea.md))
- `project`: 8 endpoints ([module](modules/project.md))
- `bitbucket`: 7 endpoints ([module](modules/bitbucket.md))
- `docker`: 7 endpoints ([module](modules/docker.md))
- `environment`: 7 endpoints ([module](modules/environment.md))
- `gitlab`: 7 endpoints ([module](modules/gitlab.md))
- `registry`: 7 endpoints ([module](modules/registry.md))
- `stripe`: 7 endpoints ([module](modules/stripe.md))
- `destination`: 6 endpoints ([module](modules/destination.md))
- `github`: 6 endpoints ([module](modules/github.md))
- `licenseKey`: 6 endpoints ([module](modules/licensekey.md))
- `mounts`: 6 endpoints ([module](modules/mounts.md))
- `schedule`: 6 endpoints ([module](modules/schedule.md))
- `sshKey`: 6 endpoints ([module](modules/sshkey.md))
- `volumeBackups`: 6 endpoints ([module](modules/volumebackups.md))
- `certificates`: 4 endpoints ([module](modules/certificates.md))
- `cluster`: 4 endpoints ([module](modules/cluster.md))
- `port`: 4 endpoints ([module](modules/port.md))
- `previewDeployment`: 4 endpoints ([module](modules/previewdeployment.md))
- `redirects`: 4 endpoints ([module](modules/redirects.md))
- `security`: 4 endpoints ([module](modules/security.md))
- `whitelabeling`: 4 endpoints ([module](modules/whitelabeling.md))
- `swarm`: 3 endpoints ([module](modules/swarm.md))
- `gitProvider`: 2 endpoints ([module](modules/gitprovider.md))
- `rollback`: 2 endpoints ([module](modules/rollback.md))
- `admin`: 1 endpoints ([module](modules/admin.md))

## Regeneration

Run:

```bash
python scripts/generate_openclaw_dokploy_skill.py
python scripts/generate_openclaw_dokploy_skill.py --refresh
```

# n8n

[n8n](https://n8n.io) is a self-hostable workflow automation platform. It connects services via a node-based visual editor — think Zapier or Make, but running on your own infrastructure with no per-task pricing and full access to run custom code inside workflows.

Run it when you want to automate between internal services (Grafana alerts → Gotify, Gitea webhooks → Semaphore runs, NAS events → notifications), integrate with external APIs without building a custom app, or replace a paid automation SaaS with something you control.

The [Compose file](compose.yaml) pins the application and database images.
Verify the running versions before applying the [image update guide](../README.md#image-updates).

## Architecture

```text
Browser → Traefik (TLS + lan-only) → n8n :5678
                                          ↓
                                    n8n-postgres :5432
```

n8n and PostgreSQL 18.7 on Alpine 3.24 communicate over the private `n8n` bridge network. Only n8n also joins the shared `traefik` network. Traefik handles TLS termination and LAN-IP restriction for its HTTPS route.

n8n runs as the internal `node` user (UID/GID 1000). A root-created bind directory
does not inherit the image's ownership; prepare writable storage before startup.

## Prerequisites

Run Bash on the Linux host from `n8n/`. Deploy Traefik first.
For **fresh directories only**:

```bash
mkdir -p /mnt/SSD/Containers/n8n/{data,postgres18}
chown 1000:1000 /mnt/SSD/Containers/n8n/data
```

For existing/restored data preserve ownership and ACLs. PostgreSQL manages its
own directory; do not chown it to the app user.

## Deployment

### 1. Configure environment

```bash
cp .env.example .env
```

Generate the encryption key before starting — this value encrypts all credentials stored in workflows and **cannot be changed after first run** without making every saved credential unreadable:

```bash
openssl rand -hex 32
```

Paste the output into `N8N_ENCRYPTION_KEY` in `.env`. Store it somewhere safe (password manager, secret store).

| Variable | Description |
|---|---|
| `TZ` | Timezone (default: `America/New_York`) |
| `N8N_DOMAIN` | FQDN Traefik routes to n8n (e.g. `n8n.virtuallyboring.com`) |
| `N8N_PORT` | Host port for direct access (default: `5678`) |
| `N8N_ENCRYPTION_KEY` | AES encryption key for stored credentials — generate once, never change |
| `N8N_DB_NAME` | Postgres database name (default: `n8n`) |
| `N8N_DB_USER` | Postgres username (default: `n8n`) |
| `N8N_DB_PASSWORD` | Postgres password — set to a strong random value |

### 2. Start

```bash
docker compose up -d
docker compose logs -f n8n
```

Postgres starts first (n8n waits for its healthcheck). First boot takes ~30 seconds while n8n initialises the database schema.

### 3. Access

- **Via Traefik:** `https://<N8N_DOMAIN>` (LAN only)
- **Direct:** `http://<host-ip>:5678`

On first access n8n will prompt you to create an owner account. Complete this immediately — until an owner is registered the instance is unauthenticated.

## Storage

| Path | Contents |
|---|---|
| `/mnt/SSD/Containers/n8n/data` | App settings/key material and filesystem-backed binary data where configured |
| `/mnt/SSD/Containers/n8n/postgres18` | PostgreSQL 18 data, including workflows, executions and encrypted credentials. Mounted at `/var/lib/postgresql`. |

For a deployment upgrading from PostgreSQL 16, preserve the old `postgres`
directory and migrate its data into the new PostgreSQL 18 cluster using a
logical dump and restore. Starting with an empty `postgres18` directory
initializes a fresh database.

## Updating

### Patching PostgreSQL 18

[n8n's database policy](https://docs.n8n.io/deploy/host-n8n/configure-n8n/choose-n8ns-database.md#supported-postgresql-versions)
recommends the latest minor release within a supported major. For this
18.6 → 18.7 patch, retain the `postgres18` mount at `/var/lib/postgresql`.
Confirm the active data directory is `/var/lib/postgresql/18/docker` before
proceeding. The [fresh Compose example](https://docs.n8n.io/deploy/host-n8n/install-options/install-using-docker-compose.md)
overrides `PGDATA` to use a different layout. Copying that override here
could start an empty database.

1. Check C extension builds and indexes against the
   [18.7 release notes](https://www.postgresql.org/docs/18/release-18-7.html).
   Rehearse the [restore](#backup) and patch in isolation. Use a recovery set
   independent of earlier PostgreSQL incremental backups.
2. Pause deployment automation, schedules and webhooks. Block outbound
   integrations and client access, including the direct port. Drain executions
   and take a final cold backup. Leave both services stopped.
3. Change only the `n8n-postgres` image. Start that service alone. Stop
   immediately if PostgreSQL initializes a new cluster. Verify
   version 18.7, the same data directory and expected records through an
   authenticated connection. Check collation versions, test `uuid-ossp` if
   installed and rebuild affected indexes as directed. If using PostgreSQL
   incremental backups, start a new chain with a full backup after patching.
4. Start the unchanged n8n image with external actions blocked. Check workflow
   counts, execution history, attachments and credential decryption. Run a
   harmless manual workflow before restoring access and triggers. On failure,
   stop the stack, retain the failed state and restore the original images,
   settings, key and matching data together.

### Updating the application

n8n is pinned to the verified running `2.42.7` image plus its digest. Before
updating, review release notes and backups, then update the reviewed tag and
digest in `compose.yaml` (or review a Dependabot PR). From this directory,
deploy the selected image:

```bash
docker compose pull
docker compose up -d
```

n8n runs database migrations automatically on startup after an image update.

## Backup

Back up both directories consistently with **n8n and PostgreSQL stopped**.
Include any [external binary or execution data](https://docs.n8n.io/deploy/host-n8n/keep-n8n-running/backup-and-restore.md),
the original image/Compose settings and `N8N_ENCRYPTION_KEY`. Follow the
[shared cold backup and restore procedure](../README.md#backing-up-data).
Do not use a hardcoded `pg_dump -U n8n n8n` if your configured account/database
differs. A logical SQL backup does not replace the app files/key.

Restore both paths to empty destinations with original versions/ownership and
the original encryption key. Start PostgreSQL before n8n; keep clients, webhook
senders and workflow triggers blocked during the drill. Verify saved credentials,
representative workflows and binary attachments before reopening. Do not rotate
the encryption key or run external-effect workflows simply to test recovery.

Compare workflow and credential counts with the source before starting the
copy. Stop if an unexpectedly empty database appears. When the source
really is empty, record that limitation. Use a throwaway credential and a
local-only workflow in an isolated test to check encryption across a restart.
This cannot establish that an original credential can still be decrypted.

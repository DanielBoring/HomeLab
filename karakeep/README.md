# Karakeep

Karakeep is a self-hosted bookmark and read-later manager. You save a URL, and Karakeep fetches the page content, takes a screenshot via headless Chrome, and stores everything locally — no third-party sync service involved. It supports full-text search (powered by Meilisearch), AI-assisted automatic tagging (optional, via OpenAI), lists, highlights, and a browser extension for one-click saving.

**When to use it:** You want local control of saved content. Optional OpenAI
tagging sends selected content to an external provider; enabling its API key is
an explicit privacy/cost decision, not a purely local feature.

## Architecture

```text
Browser / Extension
        │
        ▼
   Traefik (HTTPS, lan-only)
        │
        ▼
   karakeep :3000          ← Next.js web app + API
        │
        ├──► meilisearch :7700   ← full-text search index
        └──► chrome.localhost :9222 ← headless Chromium for screenshots & content fetch
```

All three containers share an internal `karakeep` bridge network. Only `karakeep` is attached to the `traefik` network — `chrome` and `meilisearch` have no external exposure.

The Chrome sidecar is reachable through the `chrome.localhost` network alias. Chrome's DevTools endpoint rejects some requests whose `Host` header is a plain Docker service name such as `chrome`; using a `*.localhost` alias keeps the endpoint internal while satisfying Chrome's host validation.

Data is persisted to two bind-mounted directories on the host:
- `/mnt/SSD/Containers/karakeep/data` — bookmarks, attachments, user data
- `/mnt/SSD/Containers/karakeep/meilisearch` — search index

## Prerequisites

Create the host directories before first run:

```bash
mkdir -p /mnt/SSD/Containers/karakeep/data
mkdir -p /mnt/SSD/Containers/karakeep/meilisearch
```

The `traefik` external network must exist (deploy Traefik first).

## Quick Start

For a new installation only. If you already have data, follow [Updates](#updates).

```bash
cp .env.example .env
# Edit .env — fill in secrets and domain
docker compose up -d
```

Access at `https://<KARAKEEP_DOMAIN>`. Create your account on first visit.

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `KARAKEEP_DOMAIN` | yes | Domain Traefik routes to this service |
| `NEXTAUTH_SECRET` | yes | Random secret for session signing — `openssl rand -base64 36` |
| `MEILISEARCH_MASTER_KEY` | yes | Master key for Meilisearch — `openssl rand -base64 36` |
| `OPENAI_API_KEY` | no | Enables AI automatic tagging on saved bookmarks |

## Updates

All three image versions are pinned in Compose. Remove the obsolete
`KARAKEEP_VERSION` override. These steps cover Karakeep 0.33.1 and
Meilisearch 1.41.0. Check other starting versions separately. The
[0.36.0 example](https://github.com/karakeep-app/karakeep/blob/v0.36.0/docker/docker-compose.yml)
uses Meilisearch 1.55.0. This stack selects 1.60.1 for the later
[security fixes](https://github.com/meilisearch/meilisearch/releases/tag/v1.60.0).
Rehearse the complete combination on isolated copies before rollout.

1. Pause automatic deployments and writes. Use the same project, environment
   and volumes throughout. Keep the previous images locally, including the
   retired Chrome image. Stop the app before search and preserve both data
   directories and secrets together. Check free space for migration and restore.
2. On a consistent SQLite copy, check for account collisions before the
   [authentication migration](https://github.com/karakeep-app/karakeep/releases/tag/v0.34.0).
   Stop if this returns anything above zero. Resolve account ownership first.
   Expect web users to sign in again. Check that the
   [new runtime user](https://github.com/karakeep-app/karakeep/releases/tag/v0.35.0)
   can write the data directory.

   ```sql
   SELECT count(*) FROM (
     SELECT lower(email) FROM "user" GROUP BY lower(email) HAVING count(*) > 1
   );
   ```

3. Pull the reviewed images. Start only search using a temporary override.
   [The upgrade](https://github.com/karakeep-app/karakeep/blob/v0.36.0/docs/docs/06-administration/10-meilisearch-upgrade.md)
   is one-way. Keep the flag out of the permanent configuration.

   ```bash
   docker compose -f compose.yaml pull
   docker compose -f compose.yaml -f - up -d --no-deps meilisearch <<'YAML'
   services:
     meilisearch:
       environment:
         MEILI_UPGRADE_DB: "true"
   YAML
   docker compose -f compose.yaml logs --tail 30 meilisearch
   ```

4. Use the authenticated internal [tasks API](https://www.meilisearch.com/docs/reference/api/tasks)
   to check the latest `upgradeDatabase` task. Require `succeeded` for the
   intended versions and compare index counts to the baseline. Stop on errors.
   Recreate search without the override and verify health and counts again.

   ```bash
   docker compose -f compose.yaml up -d --no-deps --force-recreate meilisearch
   ```

5. Start [Chrome](https://github.com/karakeep-app/karakeep/blob/v0.36.0/docs/docs/06-administration/09-chrome-image-migration.md)
   and then the app. The new sidecar manages its own debug port. Leave the
   previous debug arguments out. Keep access restricted while verifying login,
   existing keys, old and new searches, account separation, saved files and a
   new page capture. Resume writes and automation only when all checks pass.

   ```bash
   docker compose -f compose.yaml up -d --no-deps chrome
   docker compose -f compose.yaml up -d --no-deps karakeep
   ```

If migration or checks fail, stop the replacement services and preserve the
failed copies for diagnosis. Restore the previous **paired** directories,
images, settings and secrets before starting the original services. An older
engine cannot reopen an upgraded index.

## Browser Extension

Karakeep has a browser extension for Chrome/Firefox that lets you save the current page with one click. Find it in the Karakeep web UI under Settings → Browser Extension.

## Operations and recovery

Run Linux/Bash examples from `karakeep/`. Inspect `docker compose ps` and recent
app/search/browser logs; verify login, an existing archived page and a search.
An app process alone does not prove browser captures or indexing work.

Pause clients/background jobs and stop all writers before preserving `data`
and `meilisearch` together, original images and encrypted settings/keys. Use the
[shared recovery procedure](../README.md#backing-up-data). Restore privately at
the same versions, verify bookmarks/attachments and search, then resume jobs.
Rebuild search only through the selected version's supported procedure, not by
deleting its volume as a routine fix. Keep external AI disabled during drills.

# ChangeDetection

Website change monitoring with automatic alerts. Point it at any URL and it notifies you when the page content changes — useful for tracking price drops, stock availability, policy updates, job postings, or anything on the web that doesn't have an RSS feed.

When to run this over alternatives like Visualping or built-in browser features: ChangeDetection is self-hosted, stores full history, supports complex filtering (XPath, CSS selectors, regex), and integrates with nearly every notification service via Apprise. It also handles JavaScript-heavy sites that simpler HTTP-polling tools can't reach.

Images in `compose.yaml` are frozen to the inventoried builds. See the [image update guide](../README.md#image-updates); `docker compose pull` alone does not upgrade them.

## Architecture

```text
Browser
  │
  └─► changedetection :5000  ──► changedetection-playwright :3000 (JS rendering)
                         │
                         └─► flaresolverr :8191 (Cloudflare bypass)
```

| Container | Image | Role |
|---|---|---|
| `changedetection` | lscr.io/linuxserver/changedetection.io | Main app and web UI |
| `changedetection-playwright` | dgtlmoon/sockpuppetbrowser | Headless Chromium for JS-rendered pages |

**Fetch methods — when to use each:**

| Method | When to use |
|---|---|
| HTTP (default) | Simple HTML pages, APIs, RSS feeds |
| Playwright/Chrome | Pages that require JavaScript to render content |
| FlareSolverr | Cloudflare-protected sites that block scraping |

### Networks

| Network | Type | Purpose |
|---|---|---|
| `changedetection` | internal bridge | Allows the main container to reach playwright by service name |
| `flaresolverr` | external | Shared with the FlareSolverr stack; allows `http://flaresolverr:8191` to resolve |
| `traefik` | external | Traefik ingress — required so Traefik can reach the container on its `traefik` network IP |

## Prerequisites

1. **Traefik deployed first** — it creates the external `traefik` network this stack depends on.

2. **FlareSolverr stack deployed** — it creates the external `flaresolverr` network. If deploying without FlareSolverr, remove the `flaresolverr` network entries from `compose.yaml`.

3. **Host storage directory:**
   ```sh
   mkdir -p /mnt/SSD/Containers/changedetection
   chown -R 3001:3001 /mnt/SSD/Containers/changedetection
   ```

## Quick Start

```sh
cp .env.example .env
# Edit .env as needed
docker compose up -d
```

Open `https://<CHANGEDETECTION_DOMAIN>` (or `http://<host-ip>:5000` directly).

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `TZ` | `America/New_York` | Container timezone |
| `CHANGEDETECTION_DOMAIN` | — | Traefik domain (e.g. `changedetection.virtuallyboring.com`) |
| `CHANGEDETECTION_PORT` | `5000` | Host port the UI is exposed on (fallback; Traefik is primary) |
| `FLARESOLVERR_URL` | `http://flaresolverr:8191/v1` | API endpoint passed to the app; requires the external resolver network/service |

Variables hardcoded in `compose.yaml` (rarely need changing):

| Variable | Service | Description |
|---|---|---|
| `PUID` / `PGID` | changedetection | Run as UID/GID `3001` |
| `BASE_URL` | changedetection | Uncomment only if behind a reverse proxy with a subpath |
| `PLAYWRIGHT_DRIVER_URL` | changedetection | WebSocket URL of the browser sidecar |
| `LOGGER_LEVEL` | changedetection | Log output level; set to `INFO` to suppress noisy per-watch debug console messages |
| `DEFAULT_LAUNCH_ARGS` | changedetection-playwright | Chrome launch flags |

The Playwright sidecar can emit Chrome stderr lines for DBus, GPU, WebGL, blocked resources, or site-specific `401` requests while still completing checks successfully. The stack sets `LOGGER_LEVEL=INFO` and disables GPU, software rasterizer, WebGL, 3D API, and accelerated canvas paths in the sidecar to reduce this noise in Loki without changing watch behavior.

## FlareSolverr Integration

Compose passes the API URL above; if the installed version/watch settings
require UI configuration, keep them consistent with that API endpoint:

**Settings → General → Requests → FlareSolverr API URL**
```text
http://flaresolverr:8191/v1
```

Per-watch, select **FlareSolverr** as the fetch method for any Cloudflare-protected site.

## Notifications

ChangeDetection uses [Apprise](https://github.com/caronc/apprise) for notifications. Configure URLs under **Settings → Notifications**. Common examples:

```text
# Discord
discord://webhook_id/webhook_token

# Gotify
gotify://hostname/token

# Email (SMTP)
mailto://user:password@smtp.host/to@address
```

## Storage

| Data | Host path |
|---|---|
| Config and watch data | `/mnt/SSD/Containers/changedetection/` |

## Maintenance

Review the release and update the image references in `compose.yaml` before
running these commands. See the [image update guide](../README.md#image-updates).

```sh
docker compose pull && docker compose up -d
```

Before image changes review both the app and browser compatibility and take a
consistent backup. Stop watch writers before preserving the complete `/config`
host path, original images and encrypted settings/notification credentials.
Use the [shared recovery procedure](../README.md#backing-up-data); restore with
original ownership, verify watches/history and a harmless fetch before enabling
notifications. Do not relax browser sandbox controls merely to hide errors.
The direct host UI port bypasses Traefik and must be restricted separately.

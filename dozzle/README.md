# Dozzle

Real-time Docker log viewer. Streams container logs to a browser UI via the Docker socket — stateless, no log storage.

Images in `compose.yaml` are frozen to the inventoried builds. See the [image update guide](../README.md#image-updates); `docker compose pull` alone does not upgrade them.

## Services

| Service | Port | Description |
|---|---|---|
| dozzle | 8080 internal / 8087 host default | Web UI; Traefik uses internal port 8080 |

## Prerequisites

Dozzle does not retain container logs, but `/data` persists user settings and alert configuration. Its named volume binds to an existing host directory:
Deploy Traefik first and run Linux/Bash commands from `dozzle/`. Its named volume binds to an existing host directory:

```text
/mnt/SSD/Containers/dozzle
```

Create it before deploying:

```bash
mkdir -p /mnt/SSD/Containers/dozzle
```

## Quick Start

```bash
cp .env.example .env
# Edit .env — set DOZZLE_DOMAIN at minimum
docker compose up -d
```

### Verify

```bash
docker compose ps
docker compose logs -f
```

Navigate to `https://<DOZZLE_DOMAIN>` to access the web UI.

## Configuration

`.env` variables:

| Variable | Default | Description |
|---|---|---|
| `TZ` | `UTC` in Compose; `America/New_York` in template | Timezone |
| `DOZZLE_HOSTNAME` | `homelab` | Display name for this host in the UI |
| `DOZZLE_AUTH_PROVIDER` | `none` | Auth mode: `none`, `simple`, `forward-proxy` |
| `DOZZLE_ENABLE_MCP` | `true` | Enable the read-only MCP endpoint at `/api/mcp` |
| `DOZZLE_DOMAIN` | `dozzle.localhost` | Hostname Traefik routes to Dozzle |
| `DOZZLE_PORT` | `8087` | Host port (direct access only — Traefik ignores this) |
| `DOZZLE_REMOTE_AGENT` | Empty | Optional comma-separated agent addresses, explicitly passed by Compose |

Commented-out options in `compose.yaml`:

| Variable | Description |
|---|---|
| `DOZZLE_AUTH_TTL` | Persist auth sessions (e.g. `48h`) — requires `DOZZLE_AUTH_PROVIDER=simple` |
| `DOZZLE_ENABLE_ACTIONS` | Allow start/stop/restart from UI; disabled unless deliberately configured |
| `DOZZLE_ENABLE_SHELL` | Allow shell access to containers; disabled unless deliberately configured |
| `DOZZLE_FILTER` | Limit visible containers by name or label (e.g. `name=myapp*`) |
| `DOZZLE_LEVEL` | Log verbosity: `debug`, `info`, `warn`, `error` |

A read-only socket mount does not restrict Docker API methods. Socket access is privileged even with actions/shell disabled. The direct host port also bypasses Traefik middleware; with `DOZZLE_AUTH_PROVIDER=none`, restrict all access paths to trusted clients.

## Storage

| Data | Path |
|---|---|
| User settings and alert configs | `/mnt/SSD/Containers/dozzle` |

## MCP Integration

Dozzle exposes a Streamable HTTP MCP endpoint from the same container when `DOZZLE_ENABLE_MCP=true`.

Use one of these URLs in MCP clients:

```text
https://<DOZZLE_DOMAIN>/api/mcp
http://<DOCKER_HOST>:8087/api/mcp
```

For this Homelab's Codex config, use the direct LAN endpoint:

```text
http://10.0.5.10:8087/api/mcp
```

The MCP tools are read-only and can list containers, list hosts, fetch container logs, and read container CPU/memory history.

### Client examples

Codex `config.toml`:

```toml
[mcp_servers.dozzle]
url = "http://10.0.5.10:8087/api/mcp"
```

VS Code MCP settings:

```json
{
  "servers": {
    "dozzle": {
      "type": "http",
      "url": "https://<DOZZLE_DOMAIN>/api/mcp"
    }
  }
}
```

Claude Desktop:

```json
{
  "mcpServers": {
    "dozzle": {
      "type": "streamable-http",
      "url": "https://<DOZZLE_DOMAIN>/api/mcp"
    }
  }
}
```

### Authentication notes

- With `DOZZLE_AUTH_PROVIDER=none`, clients do not need extra credentials.
- With `DOZZLE_AUTH_PROVIDER=simple`, get a JWT from `/api/token` and send it as `Authorization: Bearer <token>`.
- With `DOZZLE_AUTH_PROVIDER=forward-proxy`, connect through the same proxy path so the proxy can inject the expected auth headers.

## Monitoring Remote Hosts (Agent Mode)

By default Dozzle only sees containers on the TrueNAS host it runs on (via the local Docker socket). To also monitor containers on remote hosts — such as Proxmox nodes — deploy a Dozzle agent on each remote host and point the central Dozzle instance at them.

### 1. Deploy an agent on each remote host

Run this on each Proxmox node (or any remote Docker host):

```bash
docker run -d \
  --name dozzle-agent \
  --restart unless-stopped \
  -v /var/run/docker.sock:/var/run/docker.sock:ro \
  -p 7007:7007 \
  amir20/dozzle:v11.3.1@sha256:ba65da5af3d2147cfc2ee68ea5a6e35b75d2dff7eeff226151a65c9d77831c02 agent
```

Or as a compose service if you prefer:

```yaml
services:
  dozzle-agent:
    image: amir20/dozzle:v11.3.1@sha256:ba65da5af3d2147cfc2ee68ea5a6e35b75d2dff7eeff226151a65c9d77831c02
    container_name: dozzle-agent
    command: agent
    restart: unless-stopped
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock:ro
    ports:
      - 7007:7007
    healthcheck:
      test: ["CMD", "/dozzle", "healthcheck"]
      interval: 30s
      timeout: 10s
      retries: 3
```

### 2. Connect the central Dozzle instance to the agents

Uncomment and populate `DOZZLE_REMOTE_AGENT` in `.env`:

```env
DOZZLE_REMOTE_AGENT=<PROXMOX_IP1>:7007,<PROXMOX_IP2>:7007,<PROXMOX_IP3>:7007
```

Then restart Dozzle:

```bash
docker compose up -d
```

All three Proxmox nodes will appear as selectable hosts in the Dozzle UI alongside the TrueNAS host.

### Notes

- Agent traffic on port `7007` is TLS-encrypted — no additional setup required.
- Restrict port `7007` to your LAN (`10.0.5.0/24`) on each Proxmox node's firewall so agents aren't reachable externally.
- Each agent only exposes its own host's containers — the central Dozzle instance aggregates the views.
- Set a `DOZZLE_HOSTNAME` on each remote agent by passing `-e DOZZLE_HOSTNAME=node1` to the `docker run` command (or the equivalent env var in compose) so hosts are clearly labeled in the UI.

---

## Starter Alerts

Alerts are configured in the Dozzle UI under **Alerts** and persist in the `/data` volume. Each alert has a **Container Expression** (which containers to watch) and a **Trigger Expression** (what to match). When no container expression is needed for all containers, use `name != ""`.

### Event Alerts

Fire on Docker engine events — most reliable signal for container health, independent of log format.

| Name | Container Expression | Trigger Expression |
|---|---|---|
| Container OOM killed | `name != ""` | `name == "oom"` |
| Container died | `name != ""` | `name == "die"` |
| Container restarting | `name != ""` | `name == "restart"` |

### Log Alerts

| Name | Container Expression | Trigger Expression |
|---|---|---|
| Traefik backend errors | `name == "traefik"` | `message contains "level=error"` |
| Traefik DNS failure | `name == "traefik"` | `message contains "no such host"` |
| Database errors | `name contains "db"` | `message contains "ERROR" && message contains "Table"` |
| Semaphore task failed | `name == "semaphore"` | `message contains "Task failed"` |

### Metric Alerts

| Name | Container Expression | Trigger Expression | Notes |
|---|---|---|---|
| High CPU | `name != ""` | `cpu > 85` | Set cooldown 10+ min |
| High memory | `name != ""` | `memory > 90` | Set cooldown 10+ min |

### Tips

- **Set a 10+ minute cooldown on metric alerts** to avoid Discord spam during backups or scans
- Alert configs are stored in `/mnt/SSD/Containers/dozzle` and survive container restarts

---

## Portainer Integration

Portainer handles container management while Dozzle handles log viewing.
Portainer's deployment is outside this repository; do not assume its mount mode.
Docker socket access is privileged even when a filesystem mount uses `:ro`.

### Configure Portainer to Open Logs in Dozzle

Portainer CE/BE supports an **External Log Viewer** setting that adds a link on each container's log page, opening that container directly in Dozzle.

1. In Portainer, go to **Settings → General**.
2. Scroll to **Log Viewer** and enable **External Log Viewer**.
3. Set the URL to:
   ```text
   https://<DOZZLE_DOMAIN>/show?name={containerName}
   ```
   Replace `<DOZZLE_DOMAIN>` with your actual Dozzle domain (e.g. `dozzle.example.com`). The `{containerName}` placeholder is filled in by Portainer at click time.
4. Save settings.

Once configured, container log pages in Portainer will show an **Open in external log viewer** link that jumps directly to that container's live log stream in Dozzle.

### Notes

- The redirect happens in the browser — Portainer and Dozzle do not need to be on the same Docker network for this to work.
- If Dozzle has authentication enabled (`DOZZLE_AUTH_PROVIDER=simple` or `forward-proxy`), the browser will be prompted to log in before the log view loads.
- Dozzle resolves container names to IDs at request time. If a container was recently recreated, the link still works as long as the name is unchanged.

---

## Maintenance

### Update image

Review the release and update the image reference in `compose.yaml` before
running these commands. See the [image update guide](../README.md#image-updates).

```bash
docker compose pull
docker compose up -d
```

### Enable Simple Auth

1. Follow the selected version's [simple authentication instructions](https://dozzle.dev/guide/authentication).
   Use the same pinned image as Compose, not an unversioned generator. Generate
   the user file privately; do not put an actual password into command history
   or paste generated credentials into shared logs.
2. Store the resulting `users.yml` in `/mnt/SSD/Containers/dozzle` with restrictive
   permissions, preserving any existing users file before replacement.
3. Set `DOZZLE_AUTH_PROVIDER=simple` in `.env` and restart:
   ```bash
   docker compose up -d
   ```

### Recovery

Stop Dozzle before preserving its whole `/data` path, original images/private
settings and auth configuration with the
[shared recovery procedure](../README.md#backing-up-data). Restore privately at
the same version/ownership, verify login, visible hosts and alerts, then reconnect
agents. Docker's underlying logs need their own retention plan; Dozzle is not
their backup. Review agent/server compatibility before tag/digest updates.

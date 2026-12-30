# PegaProx

A web-based management interface for Proxmox VE clusters. It gives you a single dashboard to manage multiple hypervisors — live VM monitoring, start/stop/snapshot controls, noVNC console access, and an SSH terminal — all from a browser.

**Why run it:** Proxmox's built-in UI is per-node. PegaProx aggregates multiple nodes/clusters into one view and adds a cleaner UX for day-to-day operations.

**When it makes sense:** If you have a Proxmox cluster (even a single node) and want a lightweight management UI that's accessible via a standard HTTPS domain on your LAN.

Images in `compose.yaml` are frozen to the inventoried builds. See the [image update guide](../README.md#image-updates); `docker compose pull` alone does not upgrade them.

## Architecture

```text
Browser → HTTPS 443 → Traefik → verified HTTPS 5000 → PegaProx
```

In 1.6 the UI, API, VNC, node shell and VM terminal share one port.
Keep `PEGAPROX_BEHIND_PROXY` unset to retain backend TLS. Disable legacy
console listeners with `PEGAPROX_LEGACY_CONSOLE_PORTS=0`. No host ports
are required. The shared Docker network allows other attached containers
to reach the backend directly. Retain application authentication.

**Default credentials:** `pegaprox` / `admin` — change immediately after first login.

## Prerequisites

Deploy Traefik first; run Linux/Bash examples from `pegaprox/`.

Create the host directories before starting:

```bash
mkdir -p /mnt/SSD/Containers/pegaprox/config
mkdir -p /mnt/SSD/Containers/pegaprox/logs
```

### Backend TLS

Before deploying, place the server certificate and matching private key in
the persistent config directory as `ssl/cert.pem` and `ssl/key.pem`. Allow
only the PegaProx service account to read the key. The certificate must
include the configured hostname as a DNS subject alternative name.

Place the issuing CA certificate or the exact public self-signed server
certificate in Traefik's dynamic directory as `pegaprox-trust.crt`.
Keep all private keys out of that directory and Git. Add this file as
`pegaprox-transport.yml` there, replacing the example hostname with the
actual certificate DNS name.

```yaml
http:
  serversTransports:
    pegaprox-tls:
      serverName: pegaprox.example.com
      rootCAs:
        - /etc/traefik/dynamic/pegaprox-trust.crt
      insecureSkipVerify: false
```

Renew the backend certificate before expiry. When pinning a self-signed
certificate, update the trust file with the new public certificate and
reload the transport when rotating it. Traefik manages browser TLS separately.

### Direct Proxmox API connections

If DNS points node names at a web proxy, set `PVE_NODE_1` through
`PVE_NODE_3` as needed in the stack environment. Each value maps a node's
certificate hostname to its management IP inside this container. Unused
entries default to reserved example names and addresses. Keep the IPs
current when nodes move. These overrides do not change LAN DNS.

For a private Proxmox CA, obtain the public `/etc/pve/pve-root-ca.pem` over
a trusted connection. Build a PEM bundle containing the pinned image's
`/etc/ssl/certs/ca-certificates.crt` and that public CA in the persistent
config directory. Set `PVE_CA_BUNDLE` to its absolute container path.
Rebuild it on image or CA changes to pick up updated trust roots.
Never place a CA private key in the container or commit live certificates.

Before enabling SSL verification in the cluster settings, verify the API on
port 8006 for the primary hostname and every fallback address. Each must
match a certificate subject alternative name. Restart PegaProx and confirm
the primary login, node inventory and absence of certificate errors.

## Quick Start

```bash
cp .env.example .env
# Edit .env with your domain
docker compose up -d
```

Navigate to `https://<PEGAPROX_DOMAIN>` and log in with the default credentials.

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `TZ` | `America/New_York` | Timezone |
| `PEGAPROX_DOMAIN` | — | **Required.** Traefik domain for the web UI |

## Ports

| Port | Purpose |
|---|---|
| `443` via Traefik | Web UI, API, noVNC console, SSH terminal |

## Volumes

| Path | Purpose |
|---|---|
| `/mnt/SSD/Containers/pegaprox/config` | Configuration database |
| `/mnt/SSD/Containers/pegaprox/logs` | Application logs |

## Operations and recovery

This interface can alter VMs and open host terminals. Protect accounts, stored
credentials and allowed source networks; a dashboard is not read-only.
Check `docker compose ps`, recent logs and `/api/health` through Traefik.
Verify HTTPS to port 5000, login, the cluster inventory and console
WebSockets through port 443. Avoid VM power operations during verification.

Stop the app before preserving both paths, original images and encrypted private
settings using the [shared recovery procedure](../README.md#backing-up-data).
Restore privately at the same version/ownership, verify login and saved clusters,
then reconnect with least-privilege credentials. These are app-state backups,
not Proxmox VM backups. Review upstream migrations before changing the digest.

# Grafana

Dashboard and visualization layer for the homelab. Connects to Prometheus (and optionally Loki) over the shared `monitoring` Docker network. The Prometheus datasource is provisioned automatically — no manual setup needed after first login.

Images in `compose.yaml` are frozen to the inventoried builds. See the [image update guide](../README.md#image-updates); `docker compose pull` alone does not upgrade them.

## Prerequisites

**Deploy the [prometheus](../prometheus/) stack first** — it creates the `monitoring` Docker network this stack requires.
Traefik must already own `traefik`. Run Linux/Bash commands from `grafana/`.

Create the persistent storage directories and set ownership:

```bash
mkdir -p /mnt/SSD/Containers/grafana/provisioning/{datasources,dashboards}
chown -R 3001:3001 /mnt/SSD/Containers/grafana
cp provisioning/datasources/prometheus.yml provisioning/datasources/loki.yml \
  /mnt/SSD/Containers/grafana/provisioning/datasources/
```

Directory creation/ownership above is for a fresh installation. Back up and
compare existing provisioning before replacing files; preserve restored owners.
These host copies are what the read-only container mount reads. Updating the
repository alone does not update a previously copied host configuration.

For an existing installation, complete the [upgrade rehearsal](#upgrade-rehearsal)
before running the new image against persistent data.

## Quick Start

```bash
cp .env.example .env
nano .env  # set GRAFANA_ADMIN_PASSWORD and GRAFANA_DOMAIN
docker compose up -d
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `GRAFANA_ADMIN_USER` | No | `admin` | Admin username |
| `GRAFANA_ADMIN_PASSWORD` | Yes for new setup | — | Initial admin password; changing it does not rotate an existing account |
| `GRAFANA_DOMAIN` | Yes | — | Hostname Traefik routes to Grafana |

Grafana UI: `https://<GRAFANA_DOMAIN>` (via Traefik, LAN only)

## Datasources

The Prometheus datasource is provisioned via [provisioning/datasources/prometheus.yml](provisioning/datasources/prometheus.yml) — it points to `http://prometheus:9090` and is set as the default. No manual configuration required.

The Loki datasource is provisioned from the copied
[loki.yml](provisioning/datasources/loki.yml) at `http://loki:3100`.
Deploy Loki before expecting log queries to succeed; provisioning a URL does
not install the backend.

## Dashboards

The **Active Directory Status** dashboard can be imported in Grafana from
[`dashboards/active-directory.json`](dashboards/active-directory.json).
It combines AD1 and AD2 metrics from Prometheus with selected Windows Event Viewer
warnings, errors, authentication failures, and account lockouts from Loki. A
reading guide and each panel's information tooltip explain healthy, warning, and
problem conditions.

Import dashboards by ID from [grafana.com/grafana/dashboards](https://grafana.com/grafana/dashboards). Useful starting points:

| Dashboard | ID | Purpose |
|---|---|---|
| Node Exporter Full | 1860 | Host system metrics |
| UniFi Poller | 11315 | UniFi network stats |
| Traefik | 17346 | Traefik request metrics |
| Proxmox | 10347 | Proxmox cluster metrics |

## Plugins

Compose requests [Clock 3.2.5](https://grafana.com/grafana/plugins/grafana-clock-panel/)
at startup with `GF_PLUGINS_PREINSTALL_SYNC`. Verify its signature and version.
Allow plugin downloads or pre-stage the signed package for an offline deployment.
A change to the install list leaves existing plugin directories in place.

## Upgrade rehearsal

For an 11.6 installation, rehearse each checkpoint on an isolated copy with
outbound notifications disabled. The intermediate version is a local test
checkpoint. Review [Grafana's upgrade guidance](https://grafana.com/docs/grafana/latest/upgrade-guide/)
and current security fixes before scheduling downtime.

1. Stop Grafana for a consistent SQLite copy. Preserve data, plugins,
   provisioning, private settings and the old image. Test restoring that set.
2. While still on 11, check all dashboards and library panels for
   [Angular dependencies](https://grafana.com/docs/grafana/latest/developers/angular_deprecation/angular-plugins/).
   Review Graph → Time series, Singlestat → Stat and old Table → Table.
   Replace Discrete with State timeline and external Pie Chart with built-in
   Pie chart where used. Verify queries and visuals, save and re-export.
   With Grafana stopped, move unused `natel-discrete-panel` and
   `grafana-piechart-panel` directories outside the plugin path on the copy.
3. Before [v12](https://grafana.com/docs/grafana/latest/upgrade-guide/upgrade-v12/upgrade-v12.0/),
   check datasource UIDs and allow 2–3 times the annotation table size in free
   space. Rehearse [12.4.17](https://github.com/grafana/grafana/releases/tag/v12.4.17)
   first, then [13.3.3](https://github.com/grafana/grafana/releases/tag/v13.3.3)
   on a separate copy of the stopped checkpoint.
4. At both checkpoints verify migration logs, login, folder permissions,
   dashboard rendering, Clock, annotations, alert evaluation, integrations
   and real Prometheus and Loki queries. Check for SQLite locks and confirm
   [v13 storage migration](https://grafana.com/docs/grafana/latest/upgrade-guide/upgrade-v13/upgrade-v13.0/).
   On failure stop and restore the matching old image and full backup.
   An older binary can read stale tables in an upgraded database.

## Storage

| Data | Path |
|---|---|
| Dashboards, users, settings | `/mnt/SSD/Containers/grafana` |

## Maintenance

Review the release and update the image reference in `compose.yaml` before
running these commands. See the [image update guide](../README.md#image-updates).

```bash
docker compose pull && docker compose up -d
```

Before updates review plugin compatibility and take a consistent backup. Stop
Grafana before preserving its SQLite data, installed provisioning and original
image/settings using the [shared recovery procedure](../README.md#backing-up-data).
Restore the whole data/config set with UID 3001 access, verify existing users,
dashboards and datasource queries, then reopen access. The initial admin
environment variables do not reset an existing account.

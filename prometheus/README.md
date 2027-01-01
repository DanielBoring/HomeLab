# Prometheus

Metrics collection and storage for the homelab with 30-day retention. Prometheus joins `traefik` for its web route and the Traefik scrape target. This stack **owns and creates** the shared `monitoring` network used by Grafana, Loki, Alloy, Unpoller, and exporters.

Images in `compose.yaml` are frozen to the inventoried builds. See the [image update guide](../README.md#image-updates); `docker compose pull` alone does not upgrade them.

## Architecture

```text
[traefik :8082] -------- traefik bridge ------+
                                            |
                                     prometheus:9090
                                            |
                                      monitoring bridge
                                        /         \
                         [unpoller :9130]     [proxmox-exporter :9221]
                         [grafana, loki, alloy, ...]
```

Prometheus scrapes monitoring services through the `monitoring` bridge and Traefik through the shared `traefik` bridge. The OTLP receiver is also enabled, accepting push-based metrics at `/api/v1/otlp/v1/metrics`.

## Prerequisites

Deploy [Traefik](../traefik/README.md) first to create `traefik`. Run the commands below from this repository's `prometheus` directory on the Linux host.

Create the persistent storage directory, copy the config, and set ownership:

```bash
mkdir -p /mnt/SSD/Containers/prometheus
cp prometheus.yml /mnt/SSD/Containers/prometheus/prometheus.yml
cp capacity.rules.yml /mnt/SSD/Containers/prometheus/capacity.rules.yml
chown -R 3001:3001 /mnt/SSD/Containers/prometheus
```

**Deploy this stack before Grafana, Loki, Unpoller, and proxmox-exporter** — it creates the `monitoring` Docker network.

## Quick Start

```bash
cp .env.example .env
nano .env  # set PROMETHEUS_DOMAIN
docker compose up -d
```

| Variable | Required | Default | Description |
|---|---|---|---|
| `PROMETHEUS_DOMAIN` | Yes | — | Hostname Traefik routes to Prometheus |

Prometheus UI: `https://<PROMETHEUS_DOMAIN>` (via Traefik, LAN only)

## Adding Scrape Targets

The `grafana-mcp` job reads `http://grafana-mcp:9090/metrics` on the private `monitoring` network. Check `up{job="grafana-mcp"} == 1` and the guardrail counters after test queries. The connector serves these metrics on its own container port. No extra host port is needed.

For an existing deployment, back up the live file first and merge only the new job. The host-mounted configuration can contain site-specific job names. Validate with `promtool check config` before reloading.

Edit `/mnt/SSD/Containers/prometheus/prometheus.yml` on the host:

```yaml
scrape_configs:
  - job_name: my-service
    static_configs:
      - targets: ["my-container:port"]
```

The target container must share a Docker network with Prometheus. Use `monitoring` for monitoring services; Traefik's existing `traefik:8082` target uses the shared `traefik` bridge. Neither scrape path requires a published host port. Reload from a shell that can reach the Prometheus container:

```bash
docker exec prometheus wget -q --post-data="" -O- http://localhost:9090/-/reload
```

## Capacity alerts

Prometheus evaluates [capacity.rules.yml](capacity.rules.yml) every 30 seconds. The data volume exposes the file as `/prometheus/capacity.rules.yml`. On an existing host, back up the live files, copy the rules and merge only the `rule_files` entry into the active configuration. Preserve local scrape jobs. Check both files before reloading.

| Prometheus alert | Warning for 30 minutes | Critical for 15 minutes |
|---|---:|---:|
| `PrometheusStorageHigh` | Above 8 GiB | Above 12 GiB |
| `PrometheusHeadSeriesHigh` | Above 50,000 | Above 75,000 |
| `TrueNASContainersSpaceLow` | Below 200 GiB free | Below 100 GiB free |
| `PrometheusIngestionHigh` | Above 3,000 samples/s | Above 5,000 samples/s |

The warning band ends where the critical band begins. Changing bands starts a new hold period. Storage covers blocks, the write-ahead log and head chunks. The free-space check uses the shared `SSD/Containers` ZFS dataset. Ingestion sums five-minute rates across sample types. Missing metrics produce no matching threshold alert. These rules never change retention or remove data.

Run the [synthetic tests](capacity.test.yml) from this directory. They use the installed Prometheus image and do not send notifications.

```bash
docker run --rm --network none --entrypoint /bin/promtool \
  -v "$PWD:/checks:ro" -w /checks "$(docker compose images -q prometheus)" \
  test rules capacity.test.yml
docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml
```

After reloading, check the `homelab-capacity` group on the Prometheus Alerts page. Expect eight healthy rules. Verify existing targets and `prometheus_config_last_reload_successful == 1`.

### Grafana notification routing

The four Grafana-managed rules in **Monitoring → Prometheus capacity** are stored in Grafana. Restoring Prometheus alone will not restore these notification settings. Each rule queries one Prometheus alert name every minute and uses the existing **Discord - Grafana** contact point directly. No global policy change or separate Alertmanager is required.

To recreate a rule, substitute its alert name from the table for `ALERT_NAME` in this instant Prometheus query (A).

```promql
max by (severity) (ALERTS{alertname="ALERT_NAME",alertstate="firing",severity=~"warning|critical"})
or label_replace(vector(0), "severity", "warning", "", "")
or label_replace(vector(0), "severity", "critical", "", "")
```

Use a threshold of A above zero, no additional pending period and **Keep Last State** for query errors and no data. Include `{{ $labels.severity }}` in the notification summary. The fallback zeros clear each severity on recovery. Check that both values are zero while the Prometheus rules are inactive.

## OTLP Receiver

Enabled via `--web.enable-otlp-receiver`. Ingest endpoint: `http://prometheus:9090/api/v1/otlp/v1/metrics`.

Trade-offs to be aware of:
- Push-based ingest adds CPU overhead for OTel→Prometheus translation
- OTel attribute names with dots are mangled to underscores
- Senders control label cardinality — a poorly instrumented app can cause unbounded cardinality
- If an OTel Collector is in the stack, prefer routing through it with `prometheusremotewrite` for better control

## Storage

| Data | Path |
|---|---|
| Metrics (30-day retention) | `/mnt/SSD/Containers/prometheus` |

## Maintenance

Review the release and update the image reference in `compose.yaml` before
running these commands. See the [image update guide](../README.md#image-updates).

```bash
docker compose pull && docker compose up -d
```

Ownership/copy steps are for fresh setup; compare existing host config before
replacing it. Validate edited scrape config with
`docker compose exec prometheus promtool check config /etc/prometheus/prometheus.yml`
before a planned reload. Preserve config/settings and, if history matters,
the complete stopped TSDB using the [shared recovery procedure](../README.md#backing-up-data).
Use `stop`, not network removal, for owner-stack maintenance; coordinate
consumers separately. Restore at the compatible version and verify targets and
a historical query. Review retention/migrations before changing tag **and**
digest.

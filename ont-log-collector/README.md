# ONT log collector

The relay opens a restricted SSH session to an optical network terminal (ONT), follows its OpenWrt log buffer, and sends RFC 5424 syslog over TCP to `alloy:5514` on the external `monitoring` network. Alloy sends the resulting logs to Loki.

## Build and import the image

Build the release from a checkout of the same Git revision you will deploy. Use the image tag in `compose.yaml` and match the architecture of the target Docker host. For the Linux amd64 deployment, run these commands from the repository root.

```sh
docker build --platform linux/amd64 -t ont-log-collector-relay:2026.12.04-1 ont-log-collector
docker image save -o ont-log-collector-relay-2026.12.04-1.tar ont-log-collector-relay:2026.12.04-1
```

On the target Docker host in Portainer, open **Images → Import** and select the archive. Confirm the image list shows the versioned tag before deploying the stack. Compose uses the local image and skips registry pulls. The image contains the relay code and runtime dependencies. The SSH files are mounted separately at runtime.

Use a new image tag for changes to the build or relay code. Import that image before redeploying the corresponding Compose revision. Keep the previous image available for rollback.

## Deploy on a Docker standalone host

1. Confirm that the Docker host can reach the ONT management IPv4 address and that Alloy is on the existing `monitoring` network with TCP syslog listening on port 5514.
2. Provide a dedicated SSH key whose ONT authorization forces `/sbin/logread -f -l 1` and disables PTY, agent, port, and X11 forwarding. Verify the ONT host key independently and pin it in `known_hosts` under the same IPv4 address. Create a private directory on the Docker host with `id_ed25519` and `known_hosts` readable by UID/GID `65532:65532`. Use mode `0700` for the directory and `0600` for its files. Keep this directory outside the Git checkout.
3. In Portainer, select the Docker standalone environment and choose **Stacks → Add stack → Repository**. Choose a stack name distinct from any pilot Compose project so the pilot can be restarted for rollback. Use the repository URL, `refs/heads/main`, and Compose path `ont-log-collector/compose.yaml`. Set the environment variables from `.env.example` to their deployment values. Use the absolute host path for `ONT_SSH_DIR`. Confirm the release image is present on the selected Docker host.
4. If replacing an existing relay, stop its service before deploying the Git stack. After deployment, check that the single running relay reports `Sent the first ONT event to Alloy TCP.`.
5. From a regular ONT admin session, run `logger -t ont-collector-test '<unique-marker>'`. In Loki, search `{job="syslog",host="<ONT_LOG_HOSTNAME>",app="ont-logread"} |= "<unique-marker>"`. Verify the matching entry has a timestamp after deployment.

During a rollback, stop the Git-managed relay before restarting the previous instance. Syslog is streamed from the ONT buffer without a durable cursor, so a restart or cutover can leave a gap in collection.


## Temperature metrics

The second service fetches the 8311 HTTPS JSON endpoint and exposes the three temperature gauges on `ont-metrics:9789/metrics` inside the `monitoring` network. The exporter requires the ONT certificate's SHA-256 fingerprint in `ONT_TLS_SHA256`. Verify that fingerprint from a trusted management path before configuring it. If the ONT certificate changes, verify the replacement before updating the fingerprint. Both a certificate mismatch and an incomplete temperature payload fail the scrape.

Build and import the metrics image before deploying its Compose revision. The relay and exporter have separate tags so a metrics image update can reuse the existing relay image.

```sh
docker build --platform linux/amd64 -f ont-log-collector/Dockerfile.metrics -t ont-metrics-exporter:2026.12.05-1 ont-log-collector
docker image save -o ont-metrics-exporter-2026.12.05-1.tar ont-metrics-exporter:2026.12.05-1
```

Apply the `ont` scrape job from `prometheus/prometheus.yml` to the live Prometheus configuration, preserving deployment-specific targets. Validate the effective configuration with `promtool check config` before reloading Prometheus. Check that `up{job="ont"}` is 1 and `ont_temperature_celsius{job="ont"}` has the three sensor labels `cpu0`, `cpu1`, and `optic`.

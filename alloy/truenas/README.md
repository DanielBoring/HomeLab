# TrueNAS host metrics for Alloy

[metrics.py](metrics.py) runs once on a Linux TrueNAS host. It reads physical ZFS pool sizes and the counters for one host network interface. It sends OTLP JSON to Alloy on `127.0.0.1:4318/v1/metrics` and exits. It needs Python 3.10 or later and no third-party packages. No additional container is required.

Use this with the [Alloy stack](../README.md) on the same host. Check that the HTTP receiver is published on the default host port and that the metrics pipeline forwards to Prometheus. Use a single host per receiver with this configuration because the resource identifies the host as `nas-host` / `local`.

## Verify before scheduling

1. Run `ls /sys/class/net` on the host and identify the physical interface. Replace the sample path and `eth0` below with your own values.
2. Store the reviewed script in a persistent dataset. Only administrators should be able to replace it or write to its parent directory. Choose a nonprivileged account that can read the script, run `/usr/sbin/zpool list` and read the interface counters.
3. As that account, compare a dry run with the local measurements. The dry run prints pool and interface names, so keep its output private.

```sh
/usr/sbin/zpool list -Hp -o name,size,alloc,free
/usr/bin/python3 -I /mnt/example/monitoring/metrics.py --interface eth0 --check
```

4. Send one sample by omitting `--check`. Confirm both sources return 1 in `homelab_collector_success` in Prometheus.
5. Create a TrueNAS cron job with the same unprivileged account and an every-minute schedule. Use the following command with your replacements.

```sh
/usr/bin/python3 -I /mnt/example/monitoring/metrics.py --interface eth0
```

## Check the measurements

Wait for at least two samples before checking rates. These PromQL expressions assume one host. If a source fails, its success flag drops to zero and the script still attempts to send the other source. A missing or stale timestamp means the readings cannot be trusted.

| Measurement | PromQL |
| --- | --- |
| Seconds since last sample | `time() - homelab_sample_timestamp_seconds` |
| Physical allocation as a percentage | `100 * homelab_zpool_allocated_bytes / (homelab_zpool_size_bytes > 0)` |
| Raw free bytes | `homelab_zpool_free_bytes` |
| Incoming bytes per second | `rate(homelab_nic_rx_bytes_total[5m])` |
| Incoming dropped packets per second | `rate(homelab_nic_rx_dropped_total[5m])` |

Use dataset availability for writable space. The physical pool counters include storage overhead. For dashboards, filter readings by the matching success flag and treat a sample age above three minutes as unknown. Disable the cron job to stop sending samples. The script does not change the pool or the interface.

## Test locally

The tests use synthetic data, a mocked HTTP receiver and the OpenTelemetry protobuf definitions. From the repository root, run the following with uv.

```sh
uv run --no-project --with opentelemetry-proto python -B -m unittest discover -s alloy/truenas -v
```

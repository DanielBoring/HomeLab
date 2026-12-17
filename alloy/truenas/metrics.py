"""One TrueNAS host sample for the local Alloy OTLP/HTTP receiver."""

import argparse
import http.client
import json
import re
import subprocess
import sys
import time
from pathlib import Path

STATS = (
    "rx_bytes",
    "tx_bytes",
    "rx_packets",
    "tx_packets",
    "rx_dropped",
    "tx_dropped",
    "rx_errors",
    "tx_errors",
)


def pool_rows(report):
    rows = []
    for line in report.splitlines():
        pool, size, allocated, free = line.split("\t")
        values = [int(x) for x in (size, allocated, free)]
        if not pool or values[0] <= 0 or min(values) < 0 or max(values) > values[0]:
            raise ValueError("Bad pool data")
        for field, value in zip(("size", "allocated", "free"), values):
            rows.append(("zpool_" + field + "_bytes", value, {"zpool": pool}, False))
    if not rows:
        raise ValueError("Missing pool data")
    return rows


def pools():
    return pool_rows(
        subprocess.check_output(
            ["/usr/sbin/zpool", "list", "-Hp", "-o", "name,size,alloc,free"],
            text=True,
            timeout=10,
            env={"LC_ALL": "C", "PATH": "/usr/sbin:/usr/bin"},
        )
    )


def network(device):
    base = Path("/sys/class/net") / device
    labels = {"device": device}
    rows = [
        ("nic_" + k, int((base / "statistics" / k).read_text()), labels, True)
        for k in STATS
    ]
    rows.append(
        ("nic_up", int((base / "operstate").read_text().strip() == "up"), labels, False)
    )
    return rows


def sample(device):
    rows = []
    failures = []
    for source, fn in [("pools", pools), ("interface", lambda: network(device))]:
        try:
            rows.extend(fn())
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            failures.append(source)
            print(source, type(exc).__name__, file=sys.stderr)
        rows.append(
            (
                "collector_success",
                int(source not in failures),
                {"source": source},
                False,
            )
        )
    rows.append(("sample_timestamp_seconds", int(time.time()), {}, False))
    return rows, failures


def attrs(labels):
    return [
        {"key": key, "value": {"stringValue": value}} for key, value in labels.items()
    ]


def encode(rows):
    stamp = str(time.time_ns())
    metrics = {}
    for name, value, labels, counter in rows:
        metric = metrics.setdefault(name, {"name": "homelab_" + name})
        batch = metric.setdefault("sum" if counter else "gauge", {"dataPoints": []})
        if counter:
            batch.update(aggregationTemporality=2, isMonotonic=True)
        batch["dataPoints"].append(
            {"attributes": attrs(labels), "timeUnixNano": stamp, "asInt": str(value)}
        )
    resource = {"service.name": "nas-host", "service.instance.id": "local"}
    return json.dumps(
        {
            "resourceMetrics": [
                {
                    "resource": {"attributes": attrs(resource)},
                    "scopeMetrics": [{"metrics": list(metrics.values())}],
                }
            ]
        }
    ).encode()


def send(data):
    conn = http.client.HTTPConnection("127.0.0.1", 4318, timeout=6)
    try:
        conn.request("POST", "/v1/metrics", data, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("Alloy HTTP " + str(response.status))
        partial = json.loads(response.read() or b"{}").get("partialSuccess", {})
        if int(partial.get("rejectedDataPoints", 0)) or partial.get("errorMessage"):
            raise RuntimeError("Alloy reported partial success")
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--interface", required=True, help="Host NIC name from /sys/class/net"
    )
    parser.add_argument(
        "--check", action="store_true", help="Print this sample without sending it"
    )
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,14}", args.interface):
        parser.error("Expected a single network interface name")
    rows, errors = sample(args.interface)
    if args.check:
        for name, value, labels, _ in rows:
            print(name, value, *labels.values())
    else:
        send(encode(rows))
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())

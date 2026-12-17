import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import metrics
from google.protobuf.json_format import Parse
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
    ExportMetricsServiceRequest,
)


class TestMetrics(unittest.TestCase):
    def test_sample(self):
        with (
            patch.object(
                metrics,
                "pools",
                return_value=metrics.pool_rows(
                    "example\t20000000000000\t12000000000000\t8000000000000\n"
                    "pool-a\t500\t300\t200\npool-b\t80\t20\t60\n"
                ),
            ),
            patch.object(
                metrics,
                "network",
                return_value=[("nic_rx_bytes", 123, {"device": "test"}, True)],
            ),
        ):
            rows, errs = metrics.sample("eth0")
        self.assertFalse(errs)
        m = (
            Parse(metrics.encode(rows), ExportMetricsServiceRequest())
            .resource_metrics[0]
            .scope_metrics[0]
            .metrics
        )
        self.assertEqual(len(m[0].gauge.data_points), 3)
        self.assertEqual(
            [
                100 * a.as_int / b.as_int
                for a, b in zip(m[1].gauge.data_points, m[0].gauge.data_points)
            ],
            [60, 60, 25],
        )
        self.assertTrue(next(d for d in m if "rx_bytes" in d.name).sum.is_monotonic)

    def test_failed_zfs(self):
        with (
            patch.object(metrics, "pools", side_effect=PermissionError),
            patch.object(metrics, "network", return_value=[]),
            redirect_stderr(io.StringIO()),
        ):
            rows, errs = metrics.sample("eth0")
        self.assertEqual(errs, ["pools"])
        self.assertEqual(rows[0][1], 0)
        self.assertEqual(rows[1][1], 1)

    def test_invalid_pool_rows(self):
        for s in ["", "a\t0\t0\t0", "a\t10\t11\t0", "a\t10\t-\t0"]:
            with self.assertRaises(ValueError):
                metrics.pool_rows(s)

    @patch.object(metrics.http.client, "HTTPConnection")
    def test_send(self, c):
        r = c.return_value.getresponse.return_value
        r.status = 200
        r.read.return_value = b"{}"
        metrics.send(b"{}")
        c.assert_called_with("127.0.0.1", 4318, timeout=6)
        r.read.return_value = b'{"partialSuccess":{"rejectedDataPoints":"2"}}'
        with self.assertRaises(RuntimeError):
            metrics.send(b"{}")
        r.status = 500
        with self.assertRaises(RuntimeError):
            metrics.send(b"{}")

    def test_check_never_posts(self):
        with (
            patch.object(metrics, "sample", return_value=([], [])) as sample,
            patch.object(metrics, "send") as send,
            redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(metrics.main(["--interface", "eth0.1", "--check"]), 0)
            sample.assert_called_once_with("eth0.1")
            send.assert_not_called()

    def test_interface_rejects_paths(self):
        with patch.object(metrics, "sample") as sample, redirect_stderr(io.StringIO()):
            for value in ("", "..", "/tmp", "eth0/../other"):
                with self.assertRaises(SystemExit):
                    metrics.main(["--interface", value])
            sample.assert_not_called()

    def test_sysfs(self):
        with patch.object(metrics.Path, "read_text", autospec=True) as read:
            read.side_effect = lambda p: "up" if p.name == "operstate" else "42"
            rows = metrics.network("eth0")
            self.assertEqual(rows[-1], ("nic_up", 1, {"device": "eth0"}, False))
            self.assertEqual(len(rows), 9)
            self.assertTrue(all(r[1] == 42 and r[3] for r in rows[:-1]))
            self.assertEqual(
                read.call_args_list[0].args[0].as_posix(),
                "/sys/class/net/eth0/statistics/rx_bytes",
            )


if __name__ == "__main__":
    unittest.main()

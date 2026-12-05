import hashlib
import http.client
import json
import math
import os
import re
import ssl
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import IPv4Address


SENSORS = {"cpu0": "cpu1_tempC", "cpu1": "cpu2_tempC", "optic": "optic_tempC"}
METRICS_PATH = "/cgi-bin/luci/8311/metrics"
MAX_BODY = 16 * 1024


def read_temperatures(host, fingerprint):
    # The ONT supplies a self-signed certificate without a SAN.
    # Verify the configured SHA-256 pin before sending the HTTP request.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = http.client.HTTPSConnection(host, timeout=5, context=context)
    try:
        connection.connect()
        actual = hashlib.sha256(connection.sock.getpeercert(binary_form=True)).hexdigest()
        if actual != fingerprint:
            raise ValueError("ONT certificate fingerprint mismatch")

        connection.request("GET", METRICS_PATH)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(f"ONT metrics returned HTTP {response.status}")
        body = response.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ValueError("ONT metrics response exceeded the size limit")
        fields = json.loads(body)
        if not isinstance(fields, dict):
            raise ValueError("ONT metrics response was not a JSON object")

        temperatures = {}
        for sensor, field in SENSORS.items():
            value = fields.get(field)
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError(f"ONT temperature {field} is missing or invalid")
            temperatures[sensor] = value
        return temperatures
    finally:
        connection.close()


class MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/metrics":
            self.send_error(404)
            return

        try:
            temperatures = read_temperatures(self.server.ont_host, self.server.fingerprint)
        except (OSError, ValueError, OverflowError, http.client.HTTPException) as error:
            self.log_error("ONT metrics fetch failed: %s", error)
            self.send_error(503, "ONT temperature read failed")
            return

        lines = [
            "# HELP ont_temperature_celsius Temperature reported by the ONT.",
            "# TYPE ont_temperature_celsius gauge",
        ]
        for sensor, value in temperatures.items():
            lines.append(f'ont_temperature_celsius{{sensor="{sensor}"}} {value}')
        body = ("\n".join(lines) + "\n").encode("ascii")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        # Keep periodic successful scrapes out of the container logs.
        if code != 200:
            super().log_request(code, size)


if __name__ == "__main__":
    host = str(IPv4Address(os.environ["ONT_HOST"]))
    fingerprint = os.environ["ONT_TLS_SHA256"].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise SystemExit("ONT_TLS_SHA256 must be a certificate SHA-256 fingerprint in hex.")
    with HTTPServer(("0.0.0.0", 9789), MetricsHandler) as server:
        server.ont_host = host
        server.fingerprint = fingerprint
        server.serve_forever()

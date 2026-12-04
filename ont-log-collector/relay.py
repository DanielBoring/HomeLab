import os
import re
import socket
import subprocess
import time
from datetime import datetime, timezone
from ipaddress import IPv4Address


SSH_COMMAND = [
    "ssh", "-F", "/dev/null", "-nT",
    "-o", "BatchMode=yes",
    "-o", "IdentitiesOnly=yes",
    "-o", "StrictHostKeyChecking=yes",
    "-o", "UserKnownHostsFile=/run/ont-ssh/known_hosts",
    "-o", "GlobalKnownHostsFile=/dev/null",
    "-o", "ConnectTimeout=8",
    "-o", "ServerAliveInterval=20",
    "-o", "ServerAliveCountMax=3",
    "-i", "/run/ont-ssh/id_ed25519",
]
ALLOY = ("alloy", 5514)
RETRY_SECONDS = 15
LOG_LINE = re.compile(
    r"^(?P<device_time>[A-Za-z]{3} [A-Za-z]{3} +\d{1,2} \d\d:\d\d:\d\d \d{4}) "
    r"(?P<facility>[a-z0-9-]+)\.(?P<severity>[a-z]+) (?P<message>.+)$"
)
FACILITIES = {
    "kern": 0, "user": 1, "mail": 2, "daemon": 3, "auth": 4, "syslog": 5,
    "lpr": 6, "news": 7, "uucp": 8, "cron": 9, "authpriv": 10, "ftp": 11,
    "ntp": 12, "local0": 16, "local1": 17, "local2": 18, "local3": 19,
    "local4": 20, "local5": 21, "local6": 22, "local7": 23,
}
SEVERITIES = {
    "emerg": 0, "panic": 0, "alert": 1, "crit": 2, "err": 3, "error": 3,
    "warning": 4, "warn": 4, "notice": 5, "info": 6, "debug": 7,
}


def syslog_frame(line, collected_at, log_hostname):
    event = LOG_LINE.fullmatch(line.rstrip("\r\n"))
    if event is None:
        return None

    facility = FACILITIES.get(event["facility"], 1)
    severity = SEVERITIES.get(event["severity"], 5)
    priority = facility * 8 + severity
    timestamp = collected_at.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    body = f'device_time="{event["device_time"]}" {event["message"]}'
    message = f"<{priority}>1 {timestamp} {log_hostname} ont-logread - - - {body}"
    payload = message.encode("utf-8")
    return str(len(payload)).encode("ascii") + b" " + payload


def send_frame(frame):
    while True:
        try:
            with socket.create_connection(ALLOY, timeout=5) as connection:
                connection.sendall(frame)
            return
        except OSError as error:
            print(f"Alloy TCP send failed: {error}. Retrying in {RETRY_SECONDS}s.")
            time.sleep(RETRY_SECONDS)


def main():
    remote = f"root@{IPv4Address(os.environ['ONT_HOST'])}"
    log_hostname = os.environ["ONT_LOG_HOSTNAME"]
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,253}[A-Za-z0-9])?", log_hostname):
        raise SystemExit("ONT_LOG_HOSTNAME must be a hostname of 1 to 255 ASCII characters.")
    ssh_command = [*SSH_COMMAND, remote, "/sbin/logread -f -l 1"]

    while True:
        print("Opening ONT log stream over SSH.")
        with subprocess.Popen(
            ssh_command, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace"
        ) as session:
            sent_first_event = False
            for line in session.stdout:
                frame = syslog_frame(line, datetime.now(timezone.utc), log_hostname)
                if frame is None:
                    continue
                send_frame(frame)
                if not sent_first_event:
                    print("Sent the first ONT event to Alloy TCP.")
                    sent_first_event = True

        print(f"ONT SSH stream closed with exit {session.returncode}. Reconnecting in {RETRY_SECONDS}s.")
        time.sleep(RETRY_SECONDS)


if __name__ == "__main__":
    main()

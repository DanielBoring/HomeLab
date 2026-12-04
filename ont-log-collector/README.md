# ONT log collector

The relay opens a restricted SSH session to an optical network terminal (ONT), follows its OpenWrt log buffer, and sends RFC 5424 syslog over TCP to `alloy:5514` on the external `monitoring` network. Alloy sends the resulting logs to Loki.

## Deploy on a Docker standalone host

1. Confirm that the Docker host can reach the ONT management IPv4 address and that Alloy is on the existing `monitoring` network with TCP syslog listening on port 5514.
2. Provide a dedicated SSH key whose ONT authorization forces `/sbin/logread -f -l 1` and disables PTY, agent, port, and X11 forwarding. Verify the ONT host key independently and pin it in `known_hosts` under the same IPv4 address. Create a private directory on the Docker host with `id_ed25519` and `known_hosts` readable by UID/GID `65532:65532`. Use mode `0700` for the directory and `0600` for its files. Keep this directory outside the Git checkout.
3. In Portainer, select the Docker standalone environment and choose **Stacks → Add stack → Repository**. Choose a stack name distinct from any pilot Compose project so the pilot can be restarted for rollback. Use the repository URL, `refs/heads/main`, and Compose path `ont-log-collector/compose.yaml`. Set all three environment variables from `.env.example` to their deployment values. Use the absolute host path for `ONT_SSH_DIR`. The stack builds the relay image from this directory.
4. If replacing an existing relay, stop its service before deploying the Git stack. On a later redeploy that changes the relay source or Dockerfile, confirm Portainer built a new image and started it. After deployment, check that the single running relay reports `Sent the first ONT event to Alloy TCP.`.
5. From a regular ONT admin session, run `logger -t ont-collector-test '<unique-marker>'`. In Loki, search `{job="syslog",host="<ONT_LOG_HOSTNAME>",app="ont-logread"} |= "<unique-marker>"`. Verify the matching entry has a timestamp after deployment.

During a rollback, stop the Git-managed relay before restarting the previous instance. Syslog is streamed from the ONT buffer without a durable cursor, so a restart or cutover can leave a gap in collection.

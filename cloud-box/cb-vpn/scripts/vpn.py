#!/usr/bin/env python3
"""Manage the cloud box's shared, loopback-only Mullvad proxy."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

PROFILE = Path.home() / ".config/mullvad/wg0.conf"
PROXY = ("127.0.0.1", 18888)
URL = f"http://{PROXY[0]}:{PROXY[1]}"


def compose(*args):
    result = subprocess.run(
        ["docker", "--host", "unix:///var/run/docker.sock", "compose",
         "--env-file", "/dev/null", "-f", "compose.yaml", "-p", "catalogue-vpn",
         *args, "gluetun"],
        cwd=Path(__file__).resolve().parent,
        env={**os.environ, "MULLVAD_WIREGUARD_CONFIG": str(PROFILE)},
        stdout=subprocess.PIPE, text=True, check=True, timeout=90,
    )
    return result.stdout.strip()


def state():
    row = compose("ps", "--all", "--format", "{{.Name}} {{.State}}")
    if not row:
        return "absent"
    name, status = row.split()
    if name != "catalogue-vpn-gluetun-1":
        raise RuntimeError("Unexpected container in the catalogue-vpn project.")
    return status


def require_closed_port():
    try:
        with socket.create_connection(PROXY, timeout=2):
            raise RuntimeError(f"{URL} is still accepting connections.")
    except ConnectionRefusedError:
        pass


def verify_exit():
    result = subprocess.run(
        ["curl", "-q", "--silent", "--fail", "--proxy", URL, "--noproxy", "",
         "--max-time", "8", "https://am.i.mullvad.net/json"],
        capture_output=True, timeout=10,
    )
    if result.returncode:
        raise RuntimeError(f"Mullvad check failed (curl exit {result.returncode}).")
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or data.get("mullvad_exit_ip") is not True:
        raise RuntimeError("Mullvad did not confirm a VPN exit.")
    return data.get("mullvad_exit_ip_hostname") or "unknown server"


def run(action):
    if socket.gethostname() != "dev-cloud-box":
        raise RuntimeError("Run this helper on dev-cloud-box.")
    current = state()
    stopped = {"absent", "exited", "created"}
    if action == "disconnect" and current not in stopped:
        compose("stop", "--timeout", "15")
        current = state()
        if current not in stopped:
            raise RuntimeError(f"Could not confirm shutdown (state {current}).")
    if current in stopped:
        require_closed_port()
        if action != "connect":
            print(f"Disconnected. Gluetun is {current} and {URL} is closed.")
            return
        if not PROFILE.is_file():
            raise RuntimeError(f"Missing private WireGuard profile at {PROFILE}.")
        compose("up", "-d", "--no-recreate", "--no-deps")
        current = state()
    if current != "running":
        raise RuntimeError(f"Gluetun is {current}. Proxy unverified.")

    deadline = time.monotonic() + (45 if action == "connect" else 0)
    while True:
        try:
            server = verify_exit()
            print(f"Connected to Mullvad via {server}. HTTP proxy only at {URL}.")
            return
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Gluetun running, VPN unverified. {exc}") from exc
            time.sleep(2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["status", "connect", "disconnect"],
                        nargs="?", default="status")
    try:
        run(parser.parse_args().action)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"cb-vpn failed. {error}")

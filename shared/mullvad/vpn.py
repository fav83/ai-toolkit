#!/usr/bin/env python3

import argparse
import base64
import configparser
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cache

PROFILE = Path.home() / ".config/mullvad/wg0.conf"
DEVICE = PROFILE.with_name("device.conf")
IMPORT_LOCKS = (
    Path.home() / "projects/ai-series-dir/.local/ingestion-locks/flickreels.lock",
    *Path.home().glob(".t3/worktrees/*/*/.local/ingestion-locks/flickreels.lock"),
)
PROXY = ("127.0.0.1", 18888)
URL = f"http://{PROXY[0]}:{PROXY[1]}"
DOCKER = ["docker", "--host", "unix:///var/run/docker.sock"]
STOPPED = {"absent", "exited", "created"}
ERRORS = (OSError, RuntimeError, ValueError, subprocess.SubprocessError)


@dataclass(frozen=True)
class Deployment:
    project: str
    state: Path

    @property
    def container(self):
        return f"{self.project}-gluetun-1"

    @property
    def servers(self):
        return self.state / "servers"

    @property
    def catalogue(self):
        return self.servers / "mullvad.json"

    @property
    def location(self):
        return self.state / "location.json"


@cache
def deployment():
    config = Path(__file__).resolve().with_name("deployment.json")
    if not config.is_file():
        raise RuntimeError("Missing deployment.json. Run the shared Mullvad installer on the target VM.")
    settings = json.loads(config.read_text())
    hostname = socket.gethostname()
    if not isinstance(settings, dict) or settings.get("hostname") != hostname:
        raise RuntimeError("This VPN installation belongs to another host.")
    state = Path.home() / ".local/state"
    if settings.get("profile") == "cloud-box" and hostname == "dev-cloud-box":
        return Deployment("catalogue-vpn", state / "cb-vpn")
    if settings.get("profile") == "openclaw" and hostname != "dev-cloud-box":
        return Deployment("scout-vpn", state / "scout-vpn")
    raise RuntimeError("Invalid Mullvad deployment profile for this host.")


def command(*args, timeout=15, **kwargs):
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, check=True,
                          timeout=timeout, **kwargs).stdout.strip()


def compose(*args, location=None):
    location = location or {}
    env = dict(os.environ, MULLVAD_DEVICE_CONFIG=str(DEVICE), MULLVAD_SERVER_DIR=str(deployment().servers),
               MULLVAD_COUNTRY=location.get("country", ""), MULLVAD_CITY=location.get("city", ""),
               MULLVAD_HOSTNAME=location.get("hostname", ""))
    return command(*DOCKER, "compose", "--progress", "quiet", "--env-file", "/dev/null", "-f", "compose.yaml",
                   "-p", deployment().project, *args, "gluetun", cwd=Path(__file__).resolve().parent,
                   env=env, timeout=100)


def write_private(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def prepare_device():
    if PROFILE.stat().st_mode & 0o077:
        raise RuntimeError(f"Restrict {PROFILE} to its owner before connecting.")
    profile = configparser.ConfigParser(interpolation=None)
    try:
        profile.read_string(PROFILE.read_text())
        interface = profile["Interface"]
        key = interface["PrivateKey"]
        address = next(ipaddress.IPv4Interface(a.strip()) for a in interface["Address"].split(",") if ":" not in a)
        if len(base64.b64decode(key, validate=True)) != 32 or address.network.prefixlen != 32:
            raise ValueError
    except (configparser.Error, ValueError, KeyError, StopIteration):
        raise RuntimeError("Invalid private Mullvad WireGuard device profile.") from None
    data = f"[Interface]\nPrivateKey = {key}\nAddress = {address}\n"
    if not DEVICE.exists() or DEVICE.read_text() != data or DEVICE.stat().st_mode & 0o077:
        write_private(DEVICE, data)


def read_directory(path):
    try:
        data = json.loads(path.read_text())
        rows = [row for row in data["servers"] if row["vpn"] == "wireguard"]
        if not rows or not all(row["country"] and row["city"] and row["hostname"] for row in rows):
            raise ValueError
        return sorted(rows, key=lambda r: r["hostname"]), int(data["timestamp"])
    except (KeyError, TypeError, ValueError):
        raise RuntimeError("Invalid Gluetun server directory. Run vpn refresh while connected.") from None


def catalogue():
    if not deployment().catalogue.exists():
        image = compose("config", "--images")
        command(*DOCKER, "run", "--pull", "never", "--rm", "--network", "none",
                "--mount", f"type=bind,src={deployment().servers},dst=/gluetun/servers",
                image, "format-servers", "-mullvad")
    return read_directory(deployment().catalogue)


def code(row):
    return row["hostname"].split("-", 1)[0].upper()


def select(rows, target, city=None):
    name = target.casefold()
    for row in rows:
        if city is None and name == row["hostname"]:
            return {"hostname": row["hostname"]}
    name = {"united states": "us", "united kingdom": "gb"}.get(name, name)
    for row in rows:
        if name in (code(row).casefold(), row["country"].casefold()):
            if city is None:
                return {"country": row["country"]}
            if city.casefold() == row["city"].casefold():
                return {"country": row["country"], "city": row["city"]}
    raise RuntimeError("Unknown location. Check vpn countries or vpn servers, or run vpn refresh.")


def matches(row, location):
    return all(row.get(k) == v for k, v in location.items())


def hostnames(rows, location):
    names = {row["hostname"] for row in rows if matches(row, location)}
    if not location or not names:
        raise RuntimeError("No matching servers. Choose a location with vpn connect COUNTRY or vpn connect SERVER.")
    return names


def listing(action, target, city):
    rows, timestamp = catalogue()
    location = select(rows, target, city) if target else {}
    rows = [row for row in rows if matches(row, location)]
    countries = Counter((code(r), r["country"]) for r in rows)
    print(f"Gluetun directory  {datetime.fromtimestamp(timestamp, timezone.utc):%Y-%m-%d %H:%M UTC}"
          f"    Countries  {len(countries)}    Servers  {len(rows)}")
    if action == "countries":
        for (country, name), count in sorted(countries.items()):
            print(f"{country}  {name:<22} {count}")
    elif action == "cities":
        for name, count in sorted(Counter(row["city"] for row in rows).items()):
            print(f"{name:<24} {count}")
    elif action == "servers":
        for row in rows:
            print(f"{row['hostname']:<18} {row['country']:<20} {row['city']}")


def state():
    row = compose("ps", "--all", "--format", "{{.Name}} {{.State}}")
    if not row:
        return "absent"
    name, status = row.split()
    if name != deployment().container:
        raise RuntimeError(f"Unexpected container in {deployment().project}.")
    return status


def require_closed_port():
    try:
        with socket.create_connection(PROXY, timeout=2):
            raise RuntimeError(f"{URL} is still accepting connections.")
    except ConnectionRefusedError:
        pass


def verify_exit(expected=None):
    raw = command("curl", "-q", "--silent", "--fail", "--proxy", URL, "--noproxy", "",
                  "--proto", "=https", "--max-time", "8", "https://am.i.mullvad.net/json", timeout=10)
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("mullvad_exit_ip") is not True or not data.get("mullvad_exit_ip_hostname"):
        raise RuntimeError("Mullvad did not confirm a VPN exit.")
    server = data["mullvad_exit_ip_hostname"]
    if expected is not None and server not in expected:
        raise RuntimeError(f"Mullvad reported {server} outside the requested location.")
    return server


def connected(server):
    return f"Connected to Mullvad via {server}. HTTP proxy only at {URL}."


@contextmanager
def idle_proxy(current):
    with ExitStack() as stack:
        for path in {p.resolve() for p in IMPORT_LOCKS if p.is_file()}:
            lock = stack.enter_context(path.open("rb"))
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError("A FlickReels import is active. Wait for it to finish.") from None
        if current == "running":
            for tool in ("iptables", "ip6tables"):
                rules = command(*DOCKER, "exec", deployment().container, tool, "-S", "OUTPUT")
                if "flickreels-metadata-https-egress" in rules:
                    raise RuntimeError("An import owns the proxy firewall. Wait for its cleanup.")
        if command("ss", "-Hnt", "state", "established", f"( dport = :{PROXY[1]} or sport = :{PROXY[1]} )"):
            raise RuntimeError("The proxy has active clients. Wait for them to finish.")
        yield


def refresh():
    verify_exit()
    with tempfile.TemporaryDirectory(dir=deployment().state) as staging:
        command(*DOCKER, "run", "--pull", "never", "--rm", "--network", f"container:{deployment().container}",
                "--mount", f"type=bind,src={staging},dst=/gluetun/servers",
                compose("config", "--images"), "update", "-providers", "mullvad", timeout=120)
        updated = Path(staging) / "mullvad.json"
        _, timestamp = read_directory(updated)
        if abs(time.time() - timestamp) > 600:
            raise RuntimeError("Gluetun did not return a fresh server list. Existing cache retained.")
        manifest = deployment().servers / "manifest.json"
        if not manifest.exists():
            (Path(staging) / "manifest.json").replace(manifest)
        updated.replace(deployment().catalogue)
    listing("refresh", None, None)


def stop():
    compose("stop", "--timeout", "15")
    if state() not in STOPPED:
        raise RuntimeError("Could not confirm Gluetun shutdown.")
    require_closed_port()


def start(location, expected):
    compose("up", "-d", "--no-deps", "--force-recreate", "--wait", "--wait-timeout", "45", location=location)
    for attempt in range(3):
        try:
            return verify_exit(expected)
        except (subprocess.SubprocessError, ValueError):
            if attempt == 2:
                raise
            time.sleep(2)


def connect(current, target, city):
    rows, _ = catalogue()
    location_file = deployment().location
    saved = json.loads(location_file.read_text()) if location_file.exists() else None
    location = select(rows, target, city) if target else saved
    expected = hostnames(rows, location or {})
    if current == "running" and location == saved:
        return verify_exit(expected)
    prepare_device()
    with idle_proxy(current):
        try:
            server = start(location, expected)
            write_private(location_file, json.dumps(location) + "\n")
            return server
        except (*ERRORS, KeyboardInterrupt) as error:
            if current not in STOPPED and saved:
                try:
                    restored = start(saved, hostnames(rows, saved))
                except ERRORS as rollback:
                    stop()
                    raise RuntimeError(f"Switch failed ({error}). Restore failed ({rollback}). Proxy stopped.") from None
                raise RuntimeError(f"Switch failed ({error}). Restored {restored}.") from None
            stop()
            raise RuntimeError(f"Connection failed ({error}). Proxy stopped.") from None


def run(args):
    if args.action in ("countries", "cities", "servers"):
        listing(args.action, args.target, args.city)
        return
    current = state()
    if current in STOPPED:
        require_closed_port()
        if args.action == "refresh":
            raise RuntimeError("Connect before refreshing. Cached listings are available offline.")
        if args.action not in ("connect", "switch"):
            print(f"Disconnected. Gluetun is {current} and {URL} is closed.")
            return
    if args.action in ("connect", "switch"):
        print(connected(connect(current, args.target, args.city)))
    elif args.action == "disconnect":
        with idle_proxy(current):
            stop()
        print(f"Disconnected. {URL} is closed.")
    elif current != "running":
        raise RuntimeError(f"Gluetun is {current}. Proxy unverified.")
    elif args.action == "refresh":
        refresh()
    else:
        print(connected(verify_exit()))


def main():
    parser = argparse.ArgumentParser(description="Manage the local Mullvad browser and HTTP proxy.")
    parser.set_defaults(target=None, city=None)
    actions = parser.add_subparsers(dest="action")
    actions.add_parser("status", help="Verify the current exit (default)")
    actions.add_parser("countries", help="List country codes and server counts")
    actions.add_parser("cities", help="List cities in a country").add_argument("target", metavar="COUNTRY")
    for name in ("servers", "connect", "switch"):
        sub = actions.add_parser(name, help={"servers": "List servers", "connect": "Connect or reuse the last selection",
                                             "switch": "Change the shared exit"}[name])
        sub.add_argument("target", nargs="?" if name != "switch" else None, metavar="LOCATION",
                         help="Country code, country name or exact hostname")
        sub.add_argument("city", nargs="?", metavar="CITY")
    actions.add_parser("disconnect", help="Stop the shared proxy")
    actions.add_parser("refresh", help="Refresh Gluetun's server list over the connected VPN")
    args = parser.parse_args()
    os.umask(0o077)
    deployment().servers.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (deployment().state / "operation.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another VPN operation is in progress.") from None
        run(args)


if __name__ == "__main__":
    try:
        main()
    except ERRORS as error:
        sys.exit(f"Mullvad VPN failed. {error}")

import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import time

HELPER = Path("/home/exedev/.local/share/scout-vpn/scripts/vpn.py")
SHAPES = {
    "vpn_status": [()],
    "vpn_countries": [()],
    "vpn_cities": [("country",)],
    "vpn_servers": [("country",), ("country", "city")],
    "vpn_connect": [("country",), ("country", "city"), ("server",)],
}


def arguments(action, params):
    if not isinstance(action, str) or not isinstance(params, dict):
        raise ValueError
    for fields in SHAPES.get(action, []):
        if set(fields) != params.keys():
            continue
        args = [action.removeprefix("vpn_")]
        for field in fields:
            value = params[field]
            pattern = r"[a-z]{2}-[a-z0-9]+-wg-[0-9]+" if field == "server" else r"[^\W_][\w .,'()-]*"
            if not isinstance(value, str) or len(value) > 64 or not re.fullmatch(pattern, value):
                raise ValueError
            if field == "country" and "-wg-" in value.casefold():
                raise ValueError
            args.append(value)
        return args
    raise ValueError


def invoke(args):
    deadline = time.monotonic() + 4
    while True:
        result = subprocess.run(
            [str(HELPER), *args], capture_output=True, text=True, timeout=260, check=False
        )
        if (args[0] == "connect" or "Another VPN operation is in progress." not in result.stderr
                or time.monotonic() >= deadline):
            break
        time.sleep(0.15)
    if result.returncode:
        if "Unknown location." in result.stderr:
            raise RuntimeError("Unknown location. Check vpn_countries, vpn_cities or vpn_servers.")
        if any(token in result.stderr for token in ("active clients", "operation is in progress", "import is active", "owns the proxy firewall")):
            raise RuntimeError("VPN busy. Wait for active clients or operations to finish before switching.")
        raise RuntimeError("VPN operation failed. Check vpn_status before continuing. Do not use a direct connection.")
    return result.stdout.strip()


def handle(message):
    if not isinstance(message, dict) or message.keys() != {"action", "params"}:
        raise ValueError
    args = arguments(message["action"], message["params"])
    text = invoke(args)
    if args[0] in {"status", "connect"}:
        if text.startswith("Disconnected.") and args[0] == "status":
            return {"ok": True, "connected": False, "text": "Mullvad is disconnected. Do not browse VPN-only targets."}
        match = re.match(r"Connected to Mullvad via ([a-z]{2}-[a-z0-9]+-wg-[0-9]+)\. ", text)
        if not match:
            raise ValueError
        server = match[1]
        rows = invoke(["servers", server]).splitlines()
        if len(rows) != 2 or rows[1].split(maxsplit=1)[0] != server:
            raise ValueError
        return {"ok": True, "connected": True, "server": server, "text": "Verified Mullvad exit for browser profile mullvad\n" + rows[1]}
    return {"ok": True, "text": text}


def serve(conn):
    conn.settimeout(5)
    try:
        with conn.makefile("rb") as stream:
            line = stream.readline(2049)
        if len(line) > 2048 or not line.endswith(b"\n"):
            raise ValueError
        reply = handle(json.loads(line))
    except RuntimeError as error:
        reply = {"ok": False, "text": str(error)}
    except (ValueError, IndexError, OSError, subprocess.SubprocessError):
        reply = {"ok": False, "text": "Invalid request or VPN result. Check the tool arguments and vpn_status."}
    conn.sendall(json.dumps(reply).encode() + b"\n")


if __name__ == "__main__":
    with socket.socket(fileno=sys.stdin.fileno()) as client:
        serve(client)

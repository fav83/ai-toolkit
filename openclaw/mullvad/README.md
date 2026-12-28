# Mullvad for OpenClaw

This plugin lets the main OpenClaw agent inspect and select the shared Mullvad exit for a dedicated browser profile. It depends on an existing Gluetun deployment. Installing it does not change system routing, configure Chrome, or tunnel other tools.

| Tool | Accepted arguments |
| --- | --- |
| `vpn_status` | None. Verifies the live exit and looks up the city. |
| `vpn_countries` | None. Lists countries and counts from the cached directory. |
| `vpn_cities` | `country` |
| `vpn_servers` | `country` and optional `city` |
| `vpn_connect` | `country` and optional `city`, or `server` alone |

For example, call `vpn_connect` with `{"country":"DE","city":"Berlin"}`, then check `vpn_status`. Use the browser tool with `profile="mullvad"` for VPN traffic. Never retry VPN-only requests through the default profile or web fetch. Switching affects all clients of this proxy. The helper refuses to switch while clients are active. Close active VPN tabs and let connections drain before retrying.

## Host prerequisites

- Linux with systemd, Python 3.12, and an existing OpenClaw installation. Tested with OpenClaw 2026.12.21.
- Separate accounts for the VPN operator (`exedev`) and OpenClaw (`openclaw`). Only the operator needs Docker and the WireGuard files.
- The [shared VPN helper](../../shared/mullvad/README.md) with the `openclaw` profile. For first setup, run `../../shared/mullvad/install.sh openclaw EXPECTED_HOSTNAME` from this directory as the operator. Connect and refresh the server directory before installing the service. The operator retains control of device provisioning.
- A separate `mullvad` Chrome profile restricted to the loopback proxy, with no direct egress. Verify this independently. The plugin cannot enforce how other tools access the internet.

## Install

Review the source before installing. From this directory on the target VM, run `./install.sh EXPECTED_HOSTNAME` as the VPN operator, replacing the argument with the intended short hostname. The installer updates the shared helper in place, copies the service and plugin into root-owned locations and starts the Unix socket.

As the OpenClaw account, register the local plugin during a maintenance window. Stopping the Gateway can close managed browser tabs. This example assumes an existing nonempty global tool allowlist with browser access. It preserves the other entries.

```bash
(
  set -euo pipefail
  systemctl --user stop openclaw-gateway
  trap 'systemctl --user start openclaw-gateway' EXIT
  allowed=$(openclaw config get tools.allow --json | python3 -c '
import json, sys
current = json.load(sys.stdin)
if not isinstance(current, list) or "browser" not in current:
    sys.exit("Expected an existing browser tool allowlist")
tools = json.load(open("/opt/scout-vpn/plugin/openclaw.plugin.json"))["contracts"]["tools"]
print(json.dumps(list(dict.fromkeys(current + tools))))
')
  openclaw plugins install --link --force --accept-capabilities /opt/scout-vpn/plugin
  openclaw config set tools.allow "$allowed" --strict-json
  openclaw config validate
)
```

Use `openclaw plugins inspect mullvad --runtime` and ask the main agent to check its VPN status in a new chat.

The socket accepts one newline-terminated JSON request per connection, up to 2048 bytes. Only members of the OpenClaw group and root can use it. The service validates action names and argument shapes, calls the fixed helper without a shell and suppresses raw helper errors. The agent has no tool for disconnecting, replacing keys, running commands or changing firewall rules. The operator remains responsible for protecting the helper and its Docker access.

## Research skill

The [Mullvad browser skill](skills/mullvad-browser/SKILL.md) guides the main agent through location selection, browser verification, bounded retries and restoration. Temporary research returns to the original server. An explicit request to stay connected elsewhere takes precedence.

From this directory, as the OpenClaw account, install the skill into the main agent's workspace. This is separate from the system service installation.

```bash
openclaw skills install --agent main ./skills/mullvad-browser
openclaw skills info --agent main mullvad-browser --json
```

Check that `eligible` and `modelVisible` are true. To update an existing installation, review any local edits first, then repeat the install with `--force`. If the running Gateway misses the change, use Refresh in Skills. In a new chat, ask for a read-only rehearsal of temporary regional research. Verify the agent identifies the starting server and explains how to check and restore it without switching during the rehearsal.

## Tests

Run from this directory. Neither test suite requires a VPN or changes the host.

```bash
python3 -B -m unittest discover -s tests
node --test tests/plugin.test.js
```

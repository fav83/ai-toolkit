# Shared Mullvad VPN

Both VMs run the same `vpn.py` and `compose.yaml`. Run the installer from the toolkit checkout on the intended host as the VPN operator. Use the actual VM hostname for `EXPECTED_HOSTNAME`. The installer checks the host, TUN, Docker Compose and pinned image, then writes the selected profile and hostname to a local `deployment.json` beside the installed helper.

| Integration | Command from repository root | Compose project | State under the operator home |
| --- | --- | --- | --- |
| CloudBox | `shared/mullvad/install.sh cloud-box dev-cloud-box` | `catalogue-vpn` | `.local/state/cb-vpn` |
| OpenClaw | `shared/mullvad/install.sh openclaw EXPECTED_HOSTNAME` | `scout-vpn` | `.local/state/scout-vpn` |

The [CloudBox skill](../../cloud-box/cb-vpn/SKILL.md) and [OpenClaw integration](../../openclaw/mullvad/README.md) use separate access controls. CloudBox keeps its skill launcher and import locks. The OpenClaw service calls the operator's fixed helper path and exposes five restricted actions. Keep the WireGuard device, state and Docker permissions local to each operator.

## Setup and upgrades

Use Linux with Python 3.12, curl, ss, Docker Compose and `/dev/net/tun`. For a new deployment, place that VM's own Mullvad WireGuard profile in `~/.config/mullvad/wg0.conf` with mode 600 inside a mode 700 directory. Run `~/.local/bin/vpn countries`, select a server with `vpn connect COUNTRY`, then run `vpn refresh`. Gluetun refreshes its directory every 24 hours.

To upgrade, repeat the install command on each host. Installation preserves the current connection and saved selection. A new container configuration takes effect on the next recreation. Use `vpn status` to verify the live exit. Switch only when idle and authorized. The helper rejects active imports and proxy clients. Only traffic explicitly sent through the loopback HTTP proxy on port 18888 uses Mullvad.

## Tests

Run from the toolkit root. These tests use temporary data and do not switch either VPN.

```bash
python3 -B -m unittest discover -s shared/mullvad/tests
(cd openclaw/mullvad && python3 -B -m unittest discover -s tests && node --test tests/plugin.test.js)
```

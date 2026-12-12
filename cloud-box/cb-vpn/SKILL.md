---
name: cb-vpn
description: Connect, disconnect, or check the shared Mullvad VPN proxy on dev-cloud-box. Use for cloud box VPN requests involving Mullvad or the local Gluetun proxy.
---

# Control the Mullvad proxy

Run the requested action on `dev-cloud-box`. Use `status` if the user only asks about connectivity or invokes the skill without an action. A disconnect interrupts all proxy clients, including catalogue imports. Only change state when requested.

```bash
~/.codex/skills/cb-vpn/scripts/vpn.py status
~/.codex/skills/cb-vpn/scripts/vpn.py connect
~/.codex/skills/cb-vpn/scripts/vpn.py disconnect
```

The helper needs access to the local Docker socket and loopback network. Use execution-tool elevation when sandboxed. It manages only the `gluetun` service in Compose project `catalogue-vpn`. The bundled manifest can recreate a missing service using the private profile at `~/.config/mullvad/wg0.conf`. Keep its contents out of chat and version control.

Report the verified state and exit server when available. If verification fails, report the error and treat the proxy as unverified. Never retry a VPN-only request over the direct connection.

Connecting makes the HTTP proxy available at `http://127.0.0.1:18888`. Only clients configured for it use Mullvad. Leave host routes, Tailscale and global proxy settings unchanged. For a requested HTTPS fetch after verification, use explicit proxy settings so `NO_PROXY` cannot bypass the tunnel.

```bash
curl -q --fail --proxy http://127.0.0.1:18888 --noproxy '' --proto '=https' -- "$url"
```

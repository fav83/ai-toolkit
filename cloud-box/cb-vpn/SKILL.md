---
name: cb-vpn
description: Connect, disconnect, check or switch the shared Mullvad proxy on dev-cloud-box. List locations or refresh Gluetun's server directory.
---

# Mullvad on dev-cloud-box

Default to `vpn status`. Change the connection only on request. If `vpn` is unavailable, use `~/.codex/skills/cb-vpn/scripts/vpn.py`.

- List cached locations with `vpn countries`, `vpn cities DE`, or `vpn servers DE Berlin`. Refresh while connected with `vpn refresh`.
- Select a location with `vpn connect DE` or `vpn connect DE Berlin`. Quote multiword names. Use exact hostnames for specific servers, e.g. `vpn switch de-ber-wg-002`.
- `vpn connect` reuses the last selection. Switching and `vpn disconnect` interrupt clients. Avoid both during imports. Never bypass busy checks.

Report the verified exit or any failure and rollback. Leave Tailscale, host routes and global proxy settings unchanged. Keep WireGuard credentials private.

Only explicit proxy clients use Mullvad. Verify the exit before VPN-only requests. Never fall back to a direct connection.

```bash
curl -q --fail --proxy http://127.0.0.1:18888 --noproxy '' --proto '=https' -- "$url"
```

## First install

Run `cloud-box/cb-vpn/scripts/install.sh` from the toolkit root. This calls `shared/mullvad/install.sh cloud-box dev-cloud-box` to install the common helper and this skill. The launcher remains `~/.local/bin/vpn`.

Keep the private Mullvad WireGuard profile at `~/.config/mullvad/wg0.conf` (mode `600`). Specify a location on first connect, then run `vpn refresh`.

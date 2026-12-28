#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ "$(hostname -s)" == "${1:?Pass the expected VM hostname}" && "$(id -un)" == exedev ]]
test -x "$HOME/.local/share/scout-vpn/scripts/vpn.py"
test -r "$HOME/.local/state/scout-vpn/servers/mullvad.json"
getent group openclaw >/dev/null
sudo install -d -m 755 /opt/scout-vpn/plugin
sudo install -m 644 plugin/{index.js,package.json,openclaw.plugin.json} /opt/scout-vpn/plugin/
sudo install -m 644 service/bridge.py /opt/scout-vpn/
sudo install -m 644 service/{scout-vpn.socket,scout-vpn@.service} /etc/systemd/system/
sudo systemd-analyze verify /etc/systemd/system/{scout-vpn.socket,scout-vpn@.service}
sudo systemctl daemon-reload
sudo systemctl enable --now scout-vpn.socket

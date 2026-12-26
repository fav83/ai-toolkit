#!/usr/bin/env bash
set -euo pipefail

source_dir="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
target="$HOME/.codex/skills/cb-vpn"
launcher="$HOME/.local/bin/vpn"
docker_cli=(docker --host unix:///var/run/docker.sock)

if [[ "$(hostname)" != dev-cloud-box || ! -c /dev/net/tun ]]; then
    echo 'Run on dev-cloud-box with /dev/net/tun available.' >&2
    exit 1
fi
for program in python3 curl ss docker; do
    command -v "$program" >/dev/null || { echo "Missing command: $program" >&2; exit 1; }
done
if [[ -e "$launcher" || -L "$launcher" ]] && [[ "$(readlink -- "$launcher" || true)" != "$target/scripts/vpn.py" ]]; then
    echo "Refusing to replace an unrelated launcher at $launcher." >&2
    exit 1
fi

"${docker_cli[@]}" version --format '{{.Server.Version}}' >/dev/null
image="$(MULLVAD_DEVICE_CONFIG="$HOME/.config/mullvad/device.conf" \
    MULLVAD_SERVER_DIR="$HOME/.local/state/cb-vpn/servers" \
    "${docker_cli[@]}" compose --env-file /dev/null -f "$source_dir/scripts/compose.yaml" config --images gluetun)"
if ! "${docker_cli[@]}" image inspect "$image" >/dev/null 2>&1; then
    "${docker_cli[@]}" pull "$image"
fi

if [[ ! "$source_dir" -ef "$target" ]]; then
    install -Dm644 "$source_dir/SKILL.md" "$target/SKILL.md"
    install -Dm644 "$source_dir/agents/openai.yaml" "$target/agents/openai.yaml"
    install -Dm644 "$source_dir/scripts/compose.yaml" "$target/scripts/compose.yaml"
    install -Dm755 "$source_dir/scripts/vpn.py" "$target/scripts/vpn.py"
    install -Dm755 "$source_dir/scripts/install.sh" "$target/scripts/install.sh"
fi
mkdir -p "$HOME/.local/bin"
if [[ ! -L "$launcher" ]]; then
    ln -s "$target/scripts/vpn.py" "$launcher"
fi
echo "Installed $launcher. The shared proxy is unchanged."
if [[ ! -f "$HOME/.config/mullvad/wg0.conf" ]]; then
    echo 'Before connecting, put your private Mullvad WireGuard profile in ~/.config/mullvad/wg0.conf with mode 600.'
fi

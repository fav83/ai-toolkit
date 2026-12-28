#!/usr/bin/env bash
set -euo pipefail

source_dir="$(cd -- "$(dirname -- "$0")" && pwd -P)"
profile="${1:?Choose cloud-box or openclaw}"
expected="${2:?Pass the expected VM hostname}"
if [[ "$(hostname)" != "$expected" || ! "$expected" =~ ^[a-zA-Z0-9.-]+$ || ! -c /dev/net/tun ]]; then
    echo "Check the target hostname and /dev/net/tun before installing." >&2
    exit 1
fi
case "$profile" in
    cloud-box)
        [[ "$expected" == dev-cloud-box ]]
        skill="$source_dir/../../cloud-box/cb-vpn"
        target="$HOME/.codex/skills/cb-vpn"
        ;;
    openclaw)
        [[ "$expected" != dev-cloud-box && "$(id -un)" == exedev ]]
        target="$HOME/.local/share/scout-vpn"
        ;;
    *)
        echo "Choose cloud-box or openclaw." >&2
        exit 1
        ;;
esac
launcher="$HOME/.local/bin/vpn"
docker_cli=(docker --host unix:///var/run/docker.sock)
for program in python3 curl ss docker; do
    command -v "$program" >/dev/null || { echo "Missing command: $program" >&2; exit 1; }
done
if [[ -e "$launcher" || -L "$launcher" ]] && [[ "$(readlink -- "$launcher" || true)" != "$target/scripts/vpn.py" ]]; then
    echo "Refusing to replace an unrelated launcher at $launcher." >&2
    exit 1
fi

"${docker_cli[@]}" version --format '{{.Server.Version}}' >/dev/null
mkdir -p "$target/scripts" "$HOME/.local/bin"
staging=$(mktemp -d "$target/scripts/.install.XXXXXXXX")
trap 'rm -rf -- "$staging"' EXIT
printf '{"profile":"%s","hostname":"%s"}\n' "$profile" "$expected" > "$staging/deployment.json"
install -m644 "$source_dir/compose.yaml" "$staging/compose.yaml"
install -m755 "$source_dir/vpn.py" "$staging/vpn.py"
image="$(cd "$staging" && python3 -B -c 'import vpn; print(vpn.compose("config", "--images"))')"
if ! "${docker_cli[@]}" image inspect "$image" >/dev/null 2>&1; then
    "${docker_cli[@]}" pull "$image"
fi
if [[ "$profile" == cloud-box ]]; then
    install -Dm644 "$skill/SKILL.md" "$target/SKILL.md"
    install -Dm644 "$skill/agents/openai.yaml" "$target/agents/openai.yaml"
fi
for file in deployment.json compose.yaml vpn.py; do
    mv -fT -- "$staging/$file" "$target/scripts/$file"
done
if [[ ! -L "$launcher" ]]; then
    ln -s "$target/scripts/vpn.py" "$launcher"
fi
echo "Installed $launcher. The shared proxy is unchanged."
if [[ ! -f "$HOME/.config/mullvad/wg0.conf" ]]; then
    echo 'Before connecting, put your private Mullvad WireGuard profile in ~/.config/mullvad/wg0.conf with mode 600.'
fi

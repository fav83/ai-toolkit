#!/usr/bin/env bash
set -euo pipefail
exec "$(dirname -- "$0")/../../../shared/mullvad/install.sh" cloud-box dev-cloud-box

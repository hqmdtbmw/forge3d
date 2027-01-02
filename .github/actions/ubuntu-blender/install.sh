#!/usr/bin/env bash
set -euo pipefail
source /etc/os-release
if [[ "$ID" != ubuntu || "$VERSION_CODENAME" != noble ]]; then
  echo "This action requires Ubuntu 24.04 (noble)." >&2
  exit 2
fi
: "${RUNNER_TEMP:?RUNNER_TEMP is required}"
sources="$RUNNER_TEMP/forge-ubuntu-noble.list"
cat > "$sources" <<'EOF'
deb http://archive.ubuntu.com/ubuntu noble main restricted universe multiverse
deb http://archive.ubuntu.com/ubuntu noble-updates main restricted universe multiverse
deb http://security.ubuntu.com/ubuntu noble-security main restricted universe multiverse
EOF
chmod 644 "$sources"
opts=(
  -o "Dir::Etc::sourcelist=$sources"
  -o "Dir::Etc::sourceparts=-"
  -o "Acquire::Retries=2"
  -o "Acquire::ForceIPv4=true"
  -o "Acquire::http::Timeout=20"
  -o "Acquire::https::Timeout=20"
  -o "APT::Update::Error-Mode=any"
  -o "DPkg::Lock::Timeout=60"
)
packages=(blender)
case "${FORGE_INSTALL_FFMPEG:-false}" in
  true) packages+=(ffmpeg) ;;
  false) ;;
  *) echo "ffmpeg must be true or false" >&2; exit 2 ;;
esac
timeout --signal=TERM --kill-after=10s 180s sudo apt-get "${opts[@]}" update
timeout --signal=TERM --kill-after=10s 420s sudo env DEBIAN_FRONTEND=noninteractive \
  apt-get "${opts[@]}" install -y --no-install-recommends "${packages[@]}"
blender --version
if [[ "${FORGE_INSTALL_FFMPEG:-false}" == true ]]; then ffmpeg -version; fi

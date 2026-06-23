#!/usr/bin/env bash
# Install the devbox CLI. Idempotent. No root required.
#
# Installs `uv` (a fast, self-contained Python tool installer) if missing, then
# installs devbox as an isolated tool exposing the `devbox` command on PATH.
set -euo pipefail

LOCAL_BIN="$HOME/.local/bin"
export PATH="$LOCAL_BIN:$PATH"

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv …"
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi

# This script ships *inside the skill* (skills/devbox/scripts/), so when it runs
# from an installed skill there is no repo around it — install from GitHub. When
# a developer runs it from a full checkout, walk up to find the repo's
# pyproject.toml and install that local copy instead.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
find_repo() {
  local dir="$SCRIPT_DIR"
  for _ in 1 2 3 4 5; do
    if [ -f "$dir/pyproject.toml" ] && grep -q '^name = "devbox"' "$dir/pyproject.toml" 2>/dev/null; then
      printf '%s' "$dir"; return 0
    fi
    dir="$(dirname "$dir")"
  done
  return 1
}

if REPO_DIR="$(find_repo)"; then
  echo "Installing devbox from local checkout: $REPO_DIR …"
  uv tool install --force "$REPO_DIR"
else
  echo "Installing devbox from GitHub …"
  uv tool install --force "git+https://github.com/devontivona/devbox"
fi

echo
echo "Installed. Make sure $LOCAL_BIN is on your PATH, then run:"
echo "    devbox --help"
echo "    devbox setup     # one-time host bootstrap"

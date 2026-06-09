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

# Prefer installing from this checkout (the repo ships SKILL.md + the CLI
# together); fall back to GitHub if run outside a checkout.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -f "$REPO_DIR/pyproject.toml" ]; then
  echo "Installing devbox from $REPO_DIR …"
  uv tool install --force "$REPO_DIR"
else
  echo "Installing devbox from GitHub …"
  uv tool install --force "git+https://github.com/devontivona/devbox"
fi

echo
echo "Installed. Make sure $LOCAL_BIN is on your PATH, then run:"
echo "    devbox --help"
echo "    devbox setup     # one-time host bootstrap"

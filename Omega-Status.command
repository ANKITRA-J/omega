#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:$PATH"
exec python3 tools/route_status.py --watch

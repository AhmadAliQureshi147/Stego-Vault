#!/bin/sh
# Launch StegoVault from this folder.
# No arguments opens the window. Extra arguments are passed through:
#   ./run.sh hide --cover cover.png --output hidden.png --message "..." --password "..." --format png
#   ./run.sh reveal --image hidden.png --password "..."

cd "$(dirname "$0")" || exit 1

# Prefer a new enough interpreter. python3 on this machine is 3.10,
# while python3.12 is installed beside it.
PY=""
for candidate in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 \
    && "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
    PY=$candidate
    break
  fi
done

if [ -z "$PY" ]; then
  echo "Python 3.11 or later is required." >&2
  exit 1
fi

VENV=".venv"
if [ ! -x "$VENV/bin/python" ]; then
  echo "Creating a local environment with $PY..."
  "$PY" -m venv "$VENV" || exit 1
fi

if ! "$VENV/bin/python" -c 'import PIL, cryptography, customtkinter, numpy' >/dev/null 2>&1; then
  echo "Installing dependencies..."
  "$VENV/bin/python" -m pip install -r requirements.txt || exit 1
fi

exec "$VENV/bin/python" -m stegovault "$@"

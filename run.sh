#!/bin/sh
# Launch StegoVault from this folder.
# The first run creates .venv and installs the libraries. Later runs open the window.
# No arguments opens the window. Extra arguments are passed through:
#   ./run.sh hide --cover cover.png --output hidden.png --message "..." --password "..." --format png
#   ./run.sh reveal --image hidden.png --password "..."

cd "$(dirname "$0")" || exit 1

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
  if command -v apt-get >/dev/null 2>&1; then
    echo "Install it with: sudo apt install python3 python3-pip python3-venv python3-tk" >&2
  elif command -v dnf >/dev/null 2>&1; then
    echo "Install it with: sudo dnf install python3 python3-pip python3-tkinter" >&2
  else
    echo "Install Python 3.11 or later, then run this file again." >&2
  fi
  exit 1
fi

PY_MM=$("$PY" -c 'import sys; print("%s.%s" % sys.version_info[:2])')

if ! "$PY" -c 'import tkinter' >/dev/null 2>&1; then
  echo "The window needs Tk, and this Python does not have it." >&2
  if command -v apt-get >/dev/null 2>&1; then
    echo "Install it with: sudo apt install python${PY_MM}-tk" >&2
  elif command -v dnf >/dev/null 2>&1; then
    echo "Install it with: sudo dnf install python3-tkinter" >&2
  fi
  exit 1
fi

if ! "$PY" -c 'import venv' >/dev/null 2>&1; then
  echo "This Python cannot create a local environment." >&2
  if command -v apt-get >/dev/null 2>&1; then
    echo "Install it with: sudo apt install python${PY_MM}-venv" >&2
  fi
  exit 1
fi

VENV=".venv"
if [ -x "$VENV/bin/python" ] && ! "$VENV/bin/python" -c 'import sys' >/dev/null 2>&1; then
  echo "Recreating the local environment..."
  rm -rf "$VENV"
fi

if [ ! -x "$VENV/bin/python" ]; then
  echo "Creating a local environment with $PY..."
  "$PY" -m venv "$VENV" || exit 1
fi

if ! "$VENV/bin/python" -c 'import PIL, cryptography, customtkinter, numpy' >/dev/null 2>&1; then
  echo "Installing dependencies. This can take a minute the first time..."
  "$VENV/bin/python" -m pip install --upgrade pip || true
  "$VENV/bin/python" -m pip install -r requirements.txt || exit 1
fi

exec "$VENV/bin/python" -m stegovault "$@"

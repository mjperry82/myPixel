#!/bin/bash
# Installs (or updates) the myPixel service from myPixel.service in this
# folder, then restarts it. Run it after cloning, and again after any git
# pull:
#
#     sudo ./install.sh
#
# It uses this folder's own location, so the folder can be anywhere. If
# there's a Python virtual environment in this folder (venv/ or .venv/), the
# service runs with its python3; otherwise with /usr/bin/python3.

set -euo pipefail

NAME=myPixel
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMD_DIR="${SYSTEMD_DIR:-/etc/systemd/system}"
TARGET="$SYSTEMD_DIR/$NAME.service"

if [ "$(id -u)" -ne 0 ] && [ "$SYSTEMD_DIR" = /etc/systemd/system ]; then
    echo "Run this with sudo:  sudo $0" >&2
    exit 1
fi

# Python: a virtual environment in this folder if there is one.
PYTHON=/usr/bin/python3
for venv in venv .venv; do
    if [ -x "$DIR/$venv/bin/python3" ]; then
        PYTHON="$DIR/$venv/bin/python3"
        break
    fi
done

# First install: make config.py from the example (never overwrites it).
if [ ! -f "$DIR/config.py" ]; then
    cp "$DIR/config.example.py" "$DIR/config.py"
    echo "Created config.py from config.example.py - edit it to suit."
fi

# Fill in the placeholders and install the service file.
sed -e "s|@DIR@|$DIR|g" -e "s|@PYTHON@|$PYTHON|g" \
    "$DIR/$NAME.service" > "$TARGET.tmp"
mv "$TARGET.tmp" "$TARGET"
chmod 644 "$TARGET"
echo "Installed $TARGET (folder $DIR, python $PYTHON)"

if [ "$SYSTEMD_DIR" = /etc/systemd/system ]; then
    systemctl daemon-reload
    systemctl enable "$NAME.service"
    systemctl restart "$NAME.service"
    systemctl --no-pager --lines=5 status "$NAME.service" || true
fi

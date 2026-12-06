#!/bin/bash
# Installs (or updates) myPixel, then restarts it. Run it after cloning, and
# again after any git pull:
#
#     sudo ./install.sh
#
# What it does:
#   1. Finds your Python virtual environment (see below) and pip installs
#      requirements.txt into it.
#   2. Makes config.py from config.example.py if there isn't one.
#   3. Installs myPixel.service as /etc/systemd/system/myPixel.service,
#      using this folder's location and the virtual environment's python3.
#   4. Enables the service (start at boot) and restarts it.
#
# Which virtual environment it uses (it never creates one):
#   - The active one, if sudo passes it through. sudo normally hides it, so
#     activate it and then run:
#         sudo --preserve-env=VIRTUAL_ENV ./install.sh
#   - Otherwise ~/.venv/myPixel in the home folder of the user who owns this
#     folder, then ~/.venv/<this folder's name>.

set -euo pipefail

NAME=myPixel
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMD_DIR="${SYSTEMD_DIR:-/etc/systemd/system}"
TARGET="$SYSTEMD_DIR/$NAME.service"

if [ "$(id -u)" -ne 0 ] && [ "$SYSTEMD_DIR" = /etc/systemd/system ]; then
    echo "Run this with sudo:  sudo $0" >&2
    exit 1
fi

# Run a command as the owner of this folder rather than root, so the files
# it creates (packages pip installs into your venv, config.py) aren't owned
# by root.
OWNER="$(stat -c %U "$DIR")"
as_owner() {
    if [ "$(id -u)" -eq 0 ] && [ "$OWNER" != root ]; then
        sudo -u "$OWNER" -H "$@"
    else
        "$@"
    fi
}

# 1. Find the virtual environment, then install the packages into it.
OWNER_HOME="$(getent passwd "$OWNER" | cut -d: -f6)"
VENV=""
for candidate in "${VIRTUAL_ENV:-}" \
                 "$OWNER_HOME/.venv/$NAME" \
                 "$OWNER_HOME/.venv/$(basename "$DIR")"; do
    if [ -n "$candidate" ] && [ -x "$candidate/bin/python3" ]; then
        VENV="$candidate"
        break
    fi
done
if [ -z "$VENV" ]; then
    echo "No virtual environment found. Either activate yours and run:" >&2
    echo "    sudo --preserve-env=VIRTUAL_ENV $0" >&2
    echo "or create one at $OWNER_HOME/.venv/$NAME" >&2
    exit 1
fi
PYTHON="$VENV/bin/python3"
echo "Using virtual environment $VENV"

if [ -f "$DIR/requirements.txt" ]; then
    echo "Installing packages from requirements.txt"
    as_owner "$PYTHON" -m pip install --disable-pip-version-check \
        -r "$DIR/requirements.txt"
else
    echo "No requirements.txt - skipping pip install."
fi

# 2. First install: make config.py from the example (never overwrites it).
if [ ! -f "$DIR/config.py" ]; then
    as_owner cp "$DIR/config.example.py" "$DIR/config.py"
    echo "Created config.py from config.example.py - edit it to suit."
fi

# 3. Fill in the placeholders and install the service file.
sed -e "s|@DIR@|$DIR|g" -e "s|@PYTHON@|$PYTHON|g" \
    "$DIR/$NAME.service" > "$TARGET.tmp"
mv "$TARGET.tmp" "$TARGET"
chmod 644 "$TARGET"
echo "Installed $TARGET (folder $DIR, python $PYTHON)"

# 4. Start it.
if [ "$SYSTEMD_DIR" = /etc/systemd/system ]; then
    systemctl daemon-reload
    systemctl enable "$NAME.service"
    systemctl restart "$NAME.service"
    systemctl --no-pager --lines=5 status "$NAME.service" || true
fi

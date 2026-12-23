#!/bin/sh
# Starts setup.py with the Python of this system.
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then exec python3 setup.py "$@"; fi
echo "Wraeclastr needs Python 3.11 or newer. Install the package python3 of your distribution and run me again."
exit 1

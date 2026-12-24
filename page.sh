#!/bin/sh
# Opens the page next to the game. The coach does this by itself.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then echo "Setup comes first. It takes about five minutes. I start it now."; exec ./setup.sh; fi
exec .venv/bin/python coach.py display "$@"

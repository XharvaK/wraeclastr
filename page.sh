#!/bin/sh
# Opens the page next to the game. The coach does this by itself.
cd "$(dirname "$0")" && exec .venv/bin/python coach.py display "$@"

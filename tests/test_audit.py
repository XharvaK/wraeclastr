"""Regression tests written during the Job 5 code audit (failing test first)."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))

import core, roster


def test_roster_about_handles_non_dict_json(tmp_path):
    folder = tmp_path / 'hero'
    (folder / 'auto').mkdir(parents=True)
    core.write_json(str(folder / 'auto' / 'last_import.json'), ['not', 'a', 'dict'])
    assert roster.about('Hero', str(folder)) == 'Hero, no import yet'

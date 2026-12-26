"""Regression tests written during the Job 5 code audit (failing test first)."""
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))

import core, now, roster


def test_roster_about_handles_non_dict_json(tmp_path):
    folder = tmp_path / 'hero'
    (folder / 'auto').mkdir(parents=True)
    core.write_json(str(folder / 'auto' / 'last_import.json'), ['not', 'a', 'dict'])
    assert roster.about('Hero', str(folder)) == 'Hero, no import yet'


def test_now_board_handles_incomplete_card_json(tmp_path, monkeypatch):
    bag = tmp_path / 'bag.json'
    mapcard = tmp_path / 'map.json'
    patch = tmp_path / 'patch.json'
    closed = tmp_path / 'closed.json'
    market = tmp_path / 'market.json'
    core.write_json(str(bag), {'lines': ['1 x Orb']})
    core.write_json(str(mapcard), {'lines': ['Run carefully']})
    core.write_json(str(patch), {'card': {'lines': ['Changed']}})
    monkeypatch.setattr(now, 'BAG', str(bag))
    monkeypatch.setattr(now, 'MAPCARD', str(mapcard))
    monkeypatch.setattr(now, 'PATCH', str(patch))
    monkeypatch.setattr(now, 'CLOSED', str(closed))
    monkeypatch.setattr(now, 'MARKET', str(market))
    assert now.board({}, []) is None

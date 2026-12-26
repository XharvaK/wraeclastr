"""The Wraeclastr and Python dependency auto-updater, tested offline with temp folders and mocked commands."""
import io, json, os, subprocess, zipfile

import pytest

import core, self_update


def _zip_bytes(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_parse_slug_and_requirements(tmp_path):
    assert self_update._parse_slug('https://github.com/octocat/hello-world.git') == 'octocat/hello-world'
    assert self_update._parse_slug('git@github.com:octocat/hello-world.git') == 'octocat/hello-world'
    assert self_update._parse_slug('https://example.com/other/repo.git') == ''
    req = tmp_path / 'requirements.txt'
    req.write_text('# comment\nlupa>=2.0\nPillow[webp]==10.0; python_version>="3.11"\ntzdata\n-r other.txt\n', encoding='utf-8')
    assert self_update.parse_requirements(str(req)) == ['lupa', 'pillow', 'tzdata']


def test_zip_rejects_traversal_and_protects_user_folders(tmp_path):
    bad = _zip_bytes({'repo-main/../evil.txt': b'bad'})
    with zipfile.ZipFile(io.BytesIO(bad)) as zf:
        with pytest.raises(ValueError, match='unsafe path'):
            self_update._safe_zip_members(zf)

    root = tmp_path / 'app'
    backups = tmp_path / 'backups'
    (root / 'tools').mkdir(parents=True)
    (root / 'player').mkdir()
    (root / 'data').mkdir()
    (root / 'tools' / 'a.py').write_text('old', encoding='utf-8')
    (root / 'player' / 'settings.toml').write_text('keep-me', encoding='utf-8')
    (root / 'data' / 'prices.json').write_text('keep-data', encoding='utf-8')

    raw = _zip_bytes({
        'repo-main/tools/a.py': b'new',
        'repo-main/tools/b.py': b'added',
        'repo-main/player/settings.toml': b'overwrite-attempt',
        'repo-main/data/prices.json': b'overwrite-attempt',
        'repo-main/.venv/bad.py': b'overwrite-attempt',
        'repo-main/review/x.md': b'overwrite-attempt',
    })
    bak = self_update._apply_zip(raw, root=str(root), backup_root=str(backups))
    assert (root / 'tools' / 'a.py').read_text(encoding='utf-8') == 'new'
    assert (root / 'tools' / 'b.py').read_text(encoding='utf-8') == 'added'
    assert (root / 'player' / 'settings.toml').read_text(encoding='utf-8') == 'keep-me'
    assert (root / 'data' / 'prices.json').read_text(encoding='utf-8') == 'keep-data'
    assert not (root / '.venv').exists() and not (root / 'review').exists()
    assert bak and (tmp_path / 'backups').exists()


def _fake_res(code=0, out='', err=''):
    return subprocess.CompletedProcess([], code, out, err)


def test_git_update_refuses_dirty_and_pulls_clean(tmp_path, monkeypatch):
    monkeypatch.setattr(self_update, 'STATE', str(tmp_path / 'self_update.json'))
    monkeypatch.setattr(self_update, 'is_git', lambda root=None: True)
    monkeypatch.setattr(self_update.update, 'stale', lambda: [])

    monkeypatch.setattr(self_update, '_run', lambda cmd, **k: _fake_res(0, ' M tools/core.py\n') if cmd[:2] == ['git', 'status'] else _fake_res(0, 'abc123\n'))
    ok, changed, msg = self_update.update_code(say=lambda *_: None)
    assert not ok and not changed and 'Local changes' in msg

    seq = iter(['', 'abc123', '', 'def456'])
    calls = []
    def fake_run(cmd, **k):
        calls.append(cmd)
        return _fake_res(0, next(seq) + '\n')
    monkeypatch.setattr(self_update, '_run', fake_run)
    ok, changed, msg = self_update.update_code(say=lambda *_: None)
    assert ok and changed and 'abc123' in msg and 'def456' in msg
    assert ['git', 'pull', '--ff-only'] in calls
    assert self_update.state()['prev_sha'] == 'abc123' and self_update.state()['sha'] == 'def456'


def test_deps_update_and_at_start_modes(tmp_path, monkeypatch):
    req = tmp_path / 'requirements.txt'
    req.write_text('lupa>=2.0\n', encoding='utf-8')
    st_file = tmp_path / 'self_update.json'
    settings_file = tmp_path / 'settings.toml'
    monkeypatch.setattr(core, 'SETTINGS', str(settings_file))
    monkeypatch.setattr(core, '_kept', {})
    monkeypatch.setattr(self_update, 'REQ', str(req))
    monkeypatch.setattr(self_update, 'STATE', str(st_file))

    self_update.set_auto(False)
    assert core.settings()['update']['auto'] == 'no'
    assert self_update.at_start(False) == ''
    assert self_update.check_deps(online=False)['req_changed'] is False

    calls = []
    monkeypatch.setattr(self_update, '_run', lambda cmd, **k: calls.append(cmd) or _fake_res(0, ''))
    ok, _ = self_update.update_deps(say=lambda *_: None)
    assert ok and self_update.state()['req_hash'] == self_update.req_digest(str(req))
    assert 'pip' in calls[0]
    req.write_text('lupa>=2.1\n', encoding='utf-8')
    assert self_update.check_deps(online=False)['req_changed'] is True
    req.write_text('lupa>=2.0\n', encoding='utf-8')

    # auto = '' asks once when update is available
    s = {k: dict(v) for k, v in core.settings().items()}
    s['update']['auto'] = ''
    core.save_settings(s)
    st_file.write_text(json.dumps(dict(checked_at=0, deps_checked_at=9999999999, req_hash=self_update.req_digest(str(req)))), encoding='utf-8')
    monkeypatch.setattr(self_update, 'check_code', lambda: dict(available=True, behind=2, dirty=False, error='', commits=[]))
    monkeypatch.setattr(self_update, 'check_deps', lambda online=True: dict(req_changed=False, outdated=[], error=''))
    note = self_update.at_start(False)
    assert 'UPDATE AVAILABLE' in note and '--auto on' in note

    # auto = 'yes' waits while playing
    self_update.set_auto(True)
    st_file.write_text(json.dumps(dict(checked_at=0, deps_checked_at=9999999999, req_hash=self_update.req_digest(str(req)))), encoding='utf-8')
    assert 'waits until the game closes' in self_update.at_start(True)

    # auto = 'yes' applies when not playing
    st_file.write_text(json.dumps(dict(checked_at=0, deps_checked_at=9999999999, req_hash=self_update.req_digest(str(req)))), encoding='utf-8')
    monkeypatch.setattr(self_update, 'update_code', lambda say=print: (True, True, 'Updated code.'))
    applied = self_update.at_start(False)
    assert 'AUTO-UPDATE' in applied and 'Updated code.' in applied


def test_what_waited_for_the_game_goes_in_right_after_it(tmp_path, monkeypatch):
    """The check during the game counted as done, so the next one came six hours later, and for whoever opens the game first never at a good moment."""
    monkeypatch.setattr(core, 'SETTINGS', str(tmp_path / 'settings.toml'))
    monkeypatch.setattr(core, '_kept', {})
    monkeypatch.setattr(self_update, 'REQ', str(tmp_path / 'none.txt'))
    monkeypatch.setattr(self_update, 'STATE', str(tmp_path / 'self_update.json'))
    self_update.set_auto(True)
    asked, done, answer = [], [], dict(available=True, behind=1, error='')
    monkeypatch.setattr(self_update, 'check_code', lambda: asked.append(1) or dict(answer))
    monkeypatch.setattr(self_update, 'check_deps', lambda online=True: dict(req_changed=False, outdated=[], error=''))
    monkeypatch.setattr(self_update, 'update_code', lambda say=print: done.append(1) or (True, True, 'Updated code.'))
    self_update.save_state(dict(checked_at=0, deps_checked_at=9999999999))
    for _ in range(3):
        assert 'waits until the game closes' in self_update.at_start(True)
    assert len(asked) == 1 and not done, 'the site is not asked again while it waits'
    answer.update(available=False, error='offline')
    assert self_update.at_start(False) == '' and not done and self_update.state()['waiting'] == ['code'], 'offline: it goes on waiting'
    answer.update(available=True, error='')
    assert 'Updated code.' in self_update.at_start(False) and len(done) == 1
    assert 'waiting' not in self_update.state() and self_update.at_start(False) == '' and len(asked) == 3, 'then every six hours as before'

    # Put in by hand in the meantime: nothing is left to do
    self_update.save_state(dict(checked_at=9999999999, deps_checked_at=9999999999, waiting=['code']))
    answer.update(available=False)
    assert self_update.at_start(False) == '' and len(done) == 1 and 'waiting' not in self_update.state()
    # Switched off: it neither asks nor waits
    self_update.set_auto(False)
    self_update.save_state(dict(checked_at=0, deps_checked_at=0, waiting=['code']))
    assert self_update.at_start(False) == '' and len(asked) == 4

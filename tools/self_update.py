#!/usr/bin/env python3
"""Keeps Wraeclastr itself and its Python packages up to date.

  coach.py upgrade --check         check for new Wraeclastr commits and outdated packages (no changes)
  coach.py upgrade --code          update Wraeclastr code only (git pull --ff-only, or GitHub archive for ZIP installs)
  coach.py upgrade --deps          upgrade Python packages listed in requirements.txt inside .venv
  coach.py upgrade                 update code and Python packages when needed
  coach.py upgrade --auto on|off   turn automatic updates at start on or off (player/settings.toml, [update] auto)

Protected folders (player/, data/, .venv/, .git/, review/) are never overwritten. When installed from git with
local edits, code updates stop cleanly rather than overwriting work. While the game is running, automatic updates
wait until the next quiet start. Standard library only.
"""
import argparse, hashlib, io, json, os, re, shutil, stat, subprocess, sys, time, urllib.error, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import core, update  # noqa: E402

STATE = os.path.join(core.DATA, 'self_update.json')
REQ = os.path.join(core.ROOT, 'requirements.txt')
CHECK_EVERY = 6 * 3600
DEPS_EVERY = 7 * 86400
PROTECTED = {'player', 'data', '.venv', '.git', 'review', '__pycache__', '.pytest_cache'}
AGENT = {'User-Agent': 'wraeclastr/1.0', 'Accept': 'application/vnd.github+json'}
BRANCH = 'main'


def is_git(root=None):
    return os.path.exists(os.path.join(root or core.ROOT, '.git'))


def state():
    return core.read_json(STATE, {})


def save_state(d):
    core.write_json(STATE, d, indent=1)
    return d


def venv_python():
    p = os.path.join(core.ROOT, '.venv', *(('Scripts', 'python.exe') if core.WINDOWS else ('bin', 'python')))
    return p if os.path.exists(p) else sys.executable


def _run(cmd, cwd=None, timeout=60):
    return subprocess.run(cmd, cwd=cwd or core.ROOT, capture_output=True, text=True, timeout=timeout, creationflags=core.HIDDEN)


def _parse_slug(url):
    m = re.search(r'github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$', (url or '').strip())
    return m[1] if m else ''


def repo_slug():
    cfg = str(core.settings().get('update', {}).get('repo') or '').strip()
    if cfg and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', cfg):
        return cfg
    if is_git():
        try:
            r = _run(['git', 'remote', 'get-url', 'origin'], timeout=10)
            if r.returncode == 0:
                return _parse_slug(r.stdout)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return ''


def req_digest(path=None):
    target = path or REQ
    try:
        with open(target, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ''


def parse_requirements(path=None):
    target = path or REQ
    names = []
    try:
        with open(target, encoding='utf-8-sig') as f:
            lines = f.read().splitlines()
    except OSError:
        return names
    for raw in lines:
        line = raw.split('#', 1)[0].split(';', 1)[0].strip()
        if not line or line.startswith('-'):
            continue
        m = re.match(r'^([A-Za-z0-9_.-]+)', line)
        if m:
            names.append(re.sub(r'[-_.]+', '-', m[1]).lower())
    return list(dict.fromkeys(names))


def _norm_pkg(name):
    return re.sub(r'[-_.]+', '-', (name or '').strip()).lower()


def _github_json(path):
    req = urllib.request.Request('https://api.github.com' + path, headers=AGENT)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def _git_branch():
    r = _run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], timeout=10)
    b = r.stdout.strip() if r.returncode == 0 else ''
    return b if b and b != 'HEAD' else BRANCH


def check_code():
    """Return dict(mode, available, dirty, behind, commits, current, latest, error)."""
    if is_git():
        out = dict(mode='git', available=False, dirty=False, behind=0, commits=[], current='', latest='', error='')
        try:
            st = _run(['git', 'status', '--porcelain'], timeout=15)
            out['dirty'] = bool(st.stdout.strip()) if st.returncode == 0 else False
            cur = _run(['git', 'rev-parse', '--short', 'HEAD'], timeout=10)
            if cur.returncode == 0:
                out['current'] = cur.stdout.strip()
            ft = _run(['git', 'fetch', '--quiet'], timeout=30)
            if ft.returncode != 0:
                out['error'] = (ft.stderr or ft.stdout or 'git fetch failed').strip()[:200]
                return out
            up = _run(['git', 'rev-parse', '--short', '@{u}'], timeout=10)
            if up.returncode != 0:
                out['error'] = 'no upstream tracking branch configured'
                return out
            out['latest'] = up.stdout.strip()
            cnt = _run(['git', 'rev-list', '--count', 'HEAD..@{u}'], timeout=10)
            if cnt.returncode == 0 and cnt.stdout.strip().isdigit():
                out['behind'] = int(cnt.stdout.strip())
                out['available'] = out['behind'] > 0
            if out['available']:
                lg = _run(['git', 'log', '--oneline', '-n', '10', 'HEAD..@{u}'], timeout=10)
                if lg.returncode == 0:
                    out['commits'] = [line.strip() for line in lg.stdout.splitlines() if line.strip()]
        except (OSError, subprocess.TimeoutExpired) as e:
            out['error'] = str(e)[:200]
        return out

    slug = repo_slug()
    out = dict(mode='zip', available=False, dirty=False, behind=0, commits=[], current=state().get('sha', ''), latest='', error='')
    if not slug:
        out['error'] = 'repository not set (put repo = "owner/name" under [update] in player/settings.toml)'
        return out
    try:
        d = _github_json(f'/repos/{slug}/commits/{BRANCH}')
        sha = str(d.get('sha') or '')[:12]
        out['latest'] = sha
        msg = ((d.get('commit') or {}).get('message') or '').splitlines()[0][:80]
        if sha and out['current'] and sha != out['current']:
            out['available'] = True
            out['behind'] = 1
            if msg:
                out['commits'] = [f'{sha[:7]} {msg}']
        elif sha and not out['current']:
            out['current'] = sha
            st = state()
            st['sha'] = sha
            save_state(st)
    except (OSError, ValueError, urllib.error.URLError, IndexError) as e:
        out['error'] = str(e)[:200]
    return out


def check_deps(online=True):
    """Return dict(req_changed, outdated, error)."""
    st = state()
    cur_hash = req_digest()
    out = dict(req_changed=bool(cur_hash and st.get('req_hash') and cur_hash != st.get('req_hash')), outdated=[], error='')
    if not online:
        return out
    wanted = set(parse_requirements())
    if not wanted:
        return out
    try:
        r = _run([venv_python(), '-m', 'pip', 'list', '--outdated', '--format=json'], timeout=40)
        if r.returncode != 0:
            out['error'] = (r.stderr or r.stdout or 'pip list failed').strip()[:200]
            return out
        items = json.loads(r.stdout or '[]')
        out['outdated'] = [x for x in items if _norm_pkg(x.get('name')) in wanted]
    except (OSError, subprocess.TimeoutExpired, ValueError) as e:
        out['error'] = str(e)[:200]
    return out


def _safe_zip_members(zf):
    """Return list of (ZipInfo, relative_parts) rejecting absolute paths and traversal."""
    out = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError(f'unsafe symlink in archive: {info.filename}')
        norm = info.filename.replace('\\', '/')
        if norm.startswith('/') or ':' in norm:
            raise ValueError(f'unsafe path in archive: {info.filename}')
        parts = [p for p in norm.split('/') if p and p != '.']
        if not parts or any(p == '..' for p in parts):
            raise ValueError(f'unsafe path in archive: {info.filename}')
        if len(parts) < 2:
            continue
        rel = parts[1:]  # strip GitHub top-level folder <repo>-<branch>/
        if rel[0] in PROTECTED:
            continue
        out.append((info, rel))
    return out


def _apply_zip(raw, root=None, backup_root=None):
    target_root = root or core.ROOT
    backups = backup_root or os.path.join(core.PLAYER, 'backups')
    stamp = core.local(time.time()).strftime('%Y-%m-%d_%H%M') + '_before_update'
    backup_dir = os.path.join(backups, stamp)
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        members = _safe_zip_members(zf)
        if not members:
            raise RuntimeError('archive had no updatable files')
        for info, rel in members:
            dest = os.path.join(target_root, *rel)
            if os.path.exists(dest):
                bak = os.path.join(backup_dir, *rel)
                os.makedirs(os.path.dirname(bak), exist_ok=True)
                shutil.copy2(dest, bak)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            tmp = core.temp_path(dest, '.upd_tmp')
            with zf.open(info) as src, open(tmp, 'wb') as dst:
                shutil.copyfileobj(src, dst)
            core.replace(tmp, dest)
    return backup_dir if os.path.isdir(backup_dir) else ''


def update_code(say=core.say):
    """Update Wraeclastr code. Return (ok, changed, message)."""
    if is_git():
        st_check = _run(['git', 'status', '--porcelain'], timeout=15)
        if st_check.returncode == 0 and st_check.stdout.strip():
            return False, False, 'Local changes found in git working tree; skipped code update so nothing is overwritten.'
        old_sha = ''
        r0 = _run(['git', 'rev-parse', '--short', 'HEAD'], timeout=10)
        if r0.returncode == 0:
            old_sha = r0.stdout.strip()
        pull = _run(['git', 'pull', '--ff-only'], timeout=60)
        if pull.returncode != 0:
            err = (pull.stderr or pull.stdout or 'git pull failed').strip()[:240]
            return False, False, f'Code update failed: {err}'
        r1 = _run(['git', 'rev-parse', '--short', 'HEAD'], timeout=10)
        new_sha = r1.stdout.strip() if r1.returncode == 0 else ''
        changed = bool(old_sha and new_sha and old_sha != new_sha)
        st = state()
        if changed:
            st['prev_sha'] = old_sha
        if new_sha:
            st['sha'] = new_sha
        st['checked_at'] = int(time.time())
        save_state(st)
        if changed:
            say(f'Updated Wraeclastr: {old_sha} to {new_sha}.')
            try:
                if update.stale():
                    update.run(say=say)
            except (Exception, SystemExit) as e:
                say(f'Post-update data refresh skipped: {e}')
            return True, True, f'Updated Wraeclastr from {old_sha} to {new_sha}.'
        return True, False, 'Wraeclastr is already up to date.'

    slug = repo_slug()
    if not slug:
        return False, False, 'Repository not configured; set repo = "owner/name" under [update] in player/settings.toml.'
    try:
        meta = _github_json(f'/repos/{slug}/commits/{BRANCH}')
        new_sha = str(meta.get('sha') or '')[:12]
        st = state()
        if new_sha and st.get('sha') == new_sha:
            st['checked_at'] = int(time.time())
            save_state(st)
            return True, False, 'Wraeclastr is already up to date.'
        url = f'https://codeload.github.com/{slug}/zip/refs/heads/{BRANCH}'
        req = urllib.request.Request(url, headers={'User-Agent': 'wraeclastr/1.0'})
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
        bak = _apply_zip(raw)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, urllib.error.URLError) as e:
        return False, False, f'Code update failed: {e}'
    old_sha = st.get('sha', '')
    if old_sha:
        st['prev_sha'] = old_sha
    if new_sha:
        st['sha'] = new_sha
    st['checked_at'] = int(time.time())
    save_state(st)
    msg = f'Updated Wraeclastr to {new_sha[:7]}' + (f' (backup in {core.shown(bak)}).' if bak else '.')
    say(msg)
    try:
        if update.stale():
            update.run(say=say)
    except (Exception, SystemExit) as e:
        say(f'Post-update data refresh skipped: {e}')
    return True, True, msg


def update_deps(say=core.say):
    """Upgrade packages in requirements.txt inside .venv. Return (ok, message)."""
    if not os.path.exists(REQ):
        return False, 'requirements.txt not found.'
    try:
        r = _run([venv_python(), '-m', 'pip', 'install', '--disable-pip-version-check', '--upgrade', '--quiet', '-r', REQ], timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f'Dependency update failed: {e}'
    if r.returncode != 0:
        err = (r.stderr or r.stdout or 'pip install failed').strip()[-240:]
        return False, f'Dependency update failed: {err}'
    st = state()
    st['req_hash'] = req_digest()
    st['deps_checked_at'] = int(time.time())
    save_state(st)
    say('Python packages are up to date.')
    return True, 'Python packages updated.'


def set_auto(enabled):
    s = {k: dict(v) for k, v in core.settings().items()}
    s.setdefault('update', {'auto': '', 'repo': ''})
    s['update']['auto'] = 'yes' if enabled else 'no'
    core.save_settings(s)
    return f"Automatic updates are {'on' if enabled else 'off'}."


def at_start(playing=False):
    """Throttled start-of-chat check. Silent when offline, disabled, or current."""
    try:
        may = str(core.settings().get('update', {}).get('auto') or '').strip().lower()
        if may == 'no':
            return ''
        now_ts = time.time()
        st = state()
        code_due = now_ts - st.get('checked_at', 0) >= CHECK_EVERY
        deps_due = now_ts - st.get('deps_checked_at', 0) >= DEPS_EVERY or bool(req_digest() and st.get('req_hash') and req_digest() != st.get('req_hash'))
        # What was found while the game ran goes in at the first start without it, however short ago that was. Whoever always
        # opens the game first would otherwise never get an update.
        waits = f'UPDATE AVAILABLE: waits until the game closes, or run  {core.CMD} upgrade .'
        waiting = st.get('waiting') or [] if may == 'yes' else []
        if playing and waiting and not code_due and not deps_due:
            return waits
        if not playing:
            code_due, deps_due = code_due or 'code' in waiting, deps_due or 'deps' in waiting
        if not code_due and not deps_due:
            return ''
        code = check_code() if code_due else dict(available=False, dirty=False, behind=0, error='')
        deps = check_deps(online=deps_due and may == 'yes') if deps_due else dict(req_changed=False, outdated=[], error='')
        st = state()
        if code_due and not code.get('error'):
            st['checked_at'] = int(now_ts)
        if deps_due and may == 'yes' and not deps.get('error'):
            st['deps_checked_at'] = int(now_ts)
        has_code = bool(code.get('available'))
        has_deps = bool(deps.get('req_changed') or deps.get('outdated'))
        # A check that failed says nothing, so what waited goes on waiting
        still = [k for k, due, found, r in (('code', code_due, has_code, code), ('deps', deps_due, has_deps, deps))
                 if (k in waiting if not due or r.get('error') else found and playing and may == 'yes')]
        st.pop('waiting', None)
        if still:
            st['waiting'] = still
        save_state(st)
        if not has_code and not has_deps:
            return ''
        if may == '':
            parts = []
            if has_code:
                parts.append(f"{code['behind']} new Wraeclastr commit{'s' if code['behind'] != 1 else ''}")
            if has_deps:
                parts.append('updated Python packages')
            return f"UPDATE AVAILABLE: {' and '.join(parts)}. Ask once whether automatic updates should stay on ({core.CMD} upgrade --auto on or off), or run  {core.CMD} upgrade ."
        if playing:
            return waits
        notes = []
        if has_code:
            ok, changed, msg = update_code(say=lambda *_: None)
            if ok and changed:
                notes.append(msg)
            elif not ok:
                notes.append(msg)
        if has_deps or (req_digest() and state().get('req_hash') and req_digest() != state().get('req_hash')):
            ok, msg = update_deps(say=lambda *_: None)
            if ok:
                notes.append(msg)
            else:
                notes.append(msg)
        return 'AUTO-UPDATE: ' + ' '.join(notes) if notes else ''
    except Exception:
        return ''


def main(argv=None):
    core.utf8()
    ap = argparse.ArgumentParser(prog='coach.py upgrade', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--code', action='store_true')
    ap.add_argument('--deps', action='store_true')
    ap.add_argument('--auto', choices=('on', 'off'))
    a = ap.parse_args(argv)
    if a.auto:
        return print(set_auto(a.auto == 'on'))
    if a.check:
        c = check_code()
        d = check_deps(online=True)
        print(f"Code ({c['mode']}): " + (f"error: {c['error']}" if c['error'] else f"{c['behind']} update(s) available" if c['available'] else f"up to date ({c['current'] or 'unknown'})") + (' [local changes present]' if c['dirty'] else ''))
        for line in c['commits']:
            print('  ' + line)
        print('Packages: ' + (f"error: {d['error']}" if d['error'] else ', '.join(f"{x['name']} {x['version']} -> {x['latest_version']}" for x in d['outdated']) if d['outdated'] else 'requirements changed' if d['req_changed'] else 'up to date'))
        return
    do_code = a.code or not a.deps
    do_deps = a.deps or not a.code
    failed = False
    if do_code:
        ok, _, msg = update_code()
        if not ok:
            print(msg)
            failed = True
        elif 'already up to date' in msg:
            print(msg)
    if do_deps:
        ok, msg = update_deps()
        if not ok:
            print(msg)
            failed = True
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()

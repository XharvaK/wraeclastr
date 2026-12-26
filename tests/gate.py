"""The gate before a push: looks for private words in every file, in every old version of it, in file names and in commit messages.

    python tests/gate.py <file with one pattern per line>

The list is a private file itself, so it has to stay outside the repository. Lines with # in front are notes. Upper and lower case count as
the same. The names of whoever plays on this PC, and of all their characters, count by themselves: they are read from player/. And no file of a
player folder may ever have been in the repository, whatever stands in it. Exit code 0 means clean. What is found is shown with its place,
never with the text around it. The one thing passed over is a public GitHub name in the author lines of a commit, see unsigned().
"""
import os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRIVATE = re.compile(r'(^|/)(player|data|\.venv|characters|imports)/|(^|/)(settings|build)\.toml$|(^|/)(plan|hunt|stash|poe_api_response|last_import)\.json$|(^|/)(?<!templates/)(HANDOFF|LEARNED|NOW)\.md$|\d{4}-\d\d-\d\d_\d{4,6}\.json$')
BINARY = re.compile(r'\.(mp3|webp|png)$', re.I)
SIGNED = re.compile(rb'^(author|committer) ([\w-]+) <\d+\+\2@users\.noreply\.github\.com>(?= \d+ [+-]\d{4}$)', re.M)


def people():
    """Everybody in player/ of this folder, as patterns. Whole words only, a character may be called like something ordinary."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import core, roster
    names = {core.settings()['you']['name'], *roster.everybody(), *(os.path.basename(f) for f in roster.everybody().values())}
    return [re.compile(rf'(?<!\w){re.escape(n)}(?!\w)', re.I) for n in sorted(names) if len(n) > 2]


def git(*a, data=None): return subprocess.run(['git', *a], cwd=ROOT, input=data, capture_output=True, check=True).stdout


def objects():
    """(kind, name, content) of everything any branch or tag can reach, old versions included."""
    names = dict(x.partition(b' ')[::2] for x in git('rev-list', '--objects', '--all').splitlines())
    raw, at = git('cat-file', '--batch', data=b'\n'.join(names) + b'\n'), 0
    while at < len(raw):
        end = raw.index(b'\n', at); sha, kind, size = raw[at:end].split(); at = end + 1
        yield kind.decode(), names.get(sha, b'').decode('utf-8', 'replace') or sha[:10].decode(), raw[at:at + int(size)]
        at += int(size) + 1


def unsigned(body):
    """A commit without the GitHub name of who made it: that is public on every commit, and a character may be called the same. Only the author lines, and
    only when name and address are both that GitHub name. A real name or a real address stays in, and so does all of the message."""
    head, gap, message = body.partition(b'\n\n')
    return SIGNED.sub(rb'\1', head) + gap + message


def main():
    words_file = os.path.abspath(sys.argv[1])
    if os.path.commonpath([words_file, ROOT]) == ROOT if os.path.splitdrive(words_file)[0].lower() == os.path.splitdrive(ROOT)[0].lower() else False: sys.exit('The list of words must not be inside the repository.')
    with open(words_file, encoding='utf-8') as f: words = [re.compile(x.strip(), re.I) for x in f if x.strip() and not x.startswith('#')]
    if not words: sys.exit('The list of words is empty.')
    words += people()
    found, n = [], 0
    files = [x for x in git('ls-files', '-co', '--exclude-standard', '-z').decode('utf-8').split('\0') if x and os.path.isfile(os.path.join(ROOT, x))]
    def look(place, text):
        if PRIVATE.search(place.partition(' ')[2]): found.append(f'{place}: a file of a player')
        for k, w in enumerate(words, 1):
            if w.search(text): found.append(f'{place}: pattern {k}')
    for name in files:
        if BINARY.search(name): look(f'file {name}', name)
        else:
            with open(os.path.join(ROOT, name), 'rb') as f: look(f'file {name}', name + '\n' + f.read().decode('utf-8', 'replace'))
    for kind, name, body in objects():
        n += 1
        if kind == 'tree': continue  # names of files come with the files
        if kind == 'commit': body = unsigned(body)
        if kind == 'blob' and BINARY.search(name): look(f'{kind} {name}', name)
        else: look(f'{kind} {name}', name + '\n' + body.decode('utf-8', 'replace'))
    for x in dict.fromkeys(found): print(x)
    print(f"{'NOT CLEAN' if found else 'clean'}: {len(files)} files, {n} objects in the history, {len(words)} patterns")
    return 1 if found else 0


if __name__ == '__main__': sys.exit(main())

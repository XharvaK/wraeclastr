"""Path of Building as a service in the background: the only place that starts, watches and ends it. Nothing here ever opens a window of it.

It is the real program with the player's own login and one timer more (pob_auto.lua). The page keeps one running for the imports, setup and
coach.py login borrow it for a minute. One rule: never two for the same folder, because they would share one login. When the player opens
Path of Building by hand, or another tool runs it from this folder, ours steps aside and comes back after.
  Windows: on a desktop of its own that no screen shows, so it has no window and no taskbar button and can never take the focus from the
           game. When the program that started it ends, for whatever reason, Windows closes it too.
  Linux:   the native port (rusty-path-of-building) in a virtual screen (Xvfb), started from a folder of links to the real one. A small
           keeper stands beside it and ends it when the program that started it is gone. NOT TESTED on a real PC yet. When it does not
           answer, the page says so and imports go by hand.
"""
import contextlib, glob, hashlib, os, shutil, signal, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), 'tools')]
import core, pc, sync  # noqa: E402

TIMER = os.path.join(HERE, 'pob_auto.lua')
TAKEN = 'Path of Building is open already'


def program():
    """The .exe in the folder of Path of Building."""
    return next(iter(sorted(glob.glob(core.pob_file('Path of Building*.exe')))), '')


def linux_command():
    """How to start the native port. The Flatpak keeps programs in a box of their own, so it cannot run the timer."""
    mine = [str(x) for x in core.settings()['pob']['start']]
    if mine: return mine if 'flatpak' not in mine[0] else []
    found = shutil.which('rusty-path-of-building')
    return [found, 'poe2'] if found else []


def command():
    """What the service runs: the program and its arguments."""
    return [program(), TIMER] if core.WINDOWS else ['xvfb-run', '-a', '-s', '-screen 0 1280x720x24', *linux_command()]


def why_not():
    """'' when Path of Building can run without a window here, or what is missing."""
    if not os.path.exists(core.pob_file('Launch.lua')): return 'Path of Building is not set up yet'
    if core.WINDOWS: return '' if program() else 'the folder of Path of Building has no program in it, only its files'
    if not linux_command(): return 'the automatic import needs rusty-path-of-building as an ordinary program (the Flatpak cannot do it)'
    return '' if shutil.which('Xvfb') and shutil.which('xvfb-run') else 'the automatic import needs Xvfb (the package is called xvfb or xorg-server-xvfb)'


def foreign(ours=0):
    """Does a Path of Building run from this folder that is not ours? The player's own, or that of another tool."""
    if core.WINDOWS: return bool(program()) and any(pid != ours for pid in pc.running(program()))
    for pid, line in pc.programs():
        if 'rusty-path-of-building' not in line.split(' ')[0] and 'rusty-path-of-building poe2' not in line: continue
        try:
            if not ours or os.getsid(pid) != ours: return True  # ours runs in a session of its own
        except OSError: pass
    return False


def lock_file():
    """One for each folder of Path of Building, wherever the page or setup was started from."""
    return os.path.join(tempfile.gettempdir(), f"wraeclastr-{hashlib.sha256(os.path.normcase(os.path.realpath(core.pob_folder())).encode()).hexdigest()[:16]}.lock")


def pause_file(): return lock_file()[:-5] + '.pause'


def at_work():
    """Does a hidden one of ours have this folder, wherever it was started from? The player's own Path of Building holds no lock."""
    held = core.grab(lock_file())
    if held: held.close()
    return not held


def paused():
    """Is that folder just getting a new version? Ten minutes at most, in case whoever did it never came back."""
    try: return time.time() - os.path.getmtime(pause_file()) < 600
    except OSError: return False


def others(ours=0):
    """Does the folder belong to somebody else now?"""
    return paused() or foreign(ours)


@contextlib.contextmanager
def aside(patience=40):
    """For a new version of Path of Building: the hidden one closes, wherever it was started from, and stays away until the block is over.
    Gives '' or why that does not work now."""
    with open(pause_file(), 'w'): pass
    held, end = None, time.time() + patience
    try:
        while not ((held := held or core.grab(lock_file())) and not foreign()) and time.time() < end: time.sleep(.5)
        yield '' if held and not foreign() else TAKEN
    finally:
        with contextlib.suppress(OSError): os.remove(pause_file())
        if held: held.close()


def environment(): return dict(os.environ, WRAECLASTR_AUTO=core.AUTO, WRAECLASTR_HIDDEN='1')


class Common:
    def __init__(self): self.process = self.held = None; self.pid = self.since = 0

    def start(self):
        """True when it runs. False when somebody else runs one from this folder."""
        if self.running(): return True
        self.held = self.held or core.grab(lock_file())
        if not self.held or others(): self.let_go(); return False
        line = command(); sys.audit('wraeclastr.start', line)  # the tests listen to this
        try: self.launch(line)
        except Exception: self.let_go(); raise
        self.since = time.time()
        return True

    def let_go(self):
        if self.held: self.held.close(); self.held = None

    def stop(self, ask, wait=6):
        """ask() tells Path of Building to close by itself, which it does between two downloads. Only when it does not listen it is ended."""
        if self.running():
            ask()
            end = time.time() + wait
            while self.running() and time.time() < end: time.sleep(0.2)
            if self.running(): self.end()
        if hasattr(self, 'cleanup'): self.cleanup()
        self.let_go()


if core.WINDOWS:
    import ctypes
    from ctypes import wintypes
    k32, u32 = ctypes.WinDLL('kernel32', use_last_error=True), ctypes.WinDLL('user32', use_last_error=True)
    H, D, DESKTOP = wintypes.HANDLE, wintypes.DWORD, 'Wraeclastr'

    class STARTUP(ctypes.Structure):
        _fields_ = [('cb', D), ('r1', wintypes.LPWSTR), ('desktop', wintypes.LPWSTR), ('title', wintypes.LPWSTR), ('x', D), ('y', D), ('w', D), ('h', D), ('cx', D), ('cy', D),
                    ('fill', D), ('flags', D), ('show', wintypes.WORD), ('r2', wintypes.WORD), ('r3', ctypes.c_void_p), ('i', H), ('o', H), ('e', H)]

    class PROCESS(ctypes.Structure):
        _fields_ = [('process', H), ('thread', H), ('pid', D), ('tid', D)]

    class LIMITS(ctypes.Structure):
        _fields_ = [('t1', ctypes.c_int64), ('t2', ctypes.c_int64), ('flags', D), ('min', ctypes.c_size_t), ('max', ctypes.c_size_t), ('active', D), ('affinity', ctypes.c_size_t),
                    ('priority', D), ('scheduling', D), ('io', ctypes.c_uint64 * 6), ('mem', ctypes.c_size_t * 4)]

    k32.CreateJobObjectW.restype = H; k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k32.SetInformationJobObject.argtypes = [H, ctypes.c_int, ctypes.c_void_p, D]
    k32.AssignProcessToJobObject.argtypes = [H, H]
    k32.WaitForSingleObject.argtypes = [H, D]; k32.TerminateProcess.argtypes = [H, wintypes.UINT]; k32.CloseHandle.argtypes = [H]; k32.ResumeThread.argtypes = [H]
    k32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL, D, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(STARTUP), ctypes.POINTER(PROCESS)]
    u32.CreateDesktopW.restype = H; u32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, D, D, ctypes.c_void_p]

    class Hidden(Common):
        desktop = job = None

        def running(self): return bool(self.process) and k32.WaitForSingleObject(self.process, 0) == 258  # still going

        def launch(self, line):
            self.desktop = self.desktop or u32.CreateDesktopW(DESKTOP, None, None, 0, 0x10000000, None)
            if not self.desktop: raise ctypes.WinError(ctypes.get_last_error())
            if not self.job:
                job, limits = k32.CreateJobObjectW(None, None), LIMITS(flags=0x2000)  # closing the job closes Path of Building
                if not job: raise ctypes.WinError(ctypes.get_last_error())
                if not k32.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                    err = ctypes.get_last_error(); k32.CloseHandle(job); self.job = None; raise ctypes.WinError(err)
                self.job = job
            s, p = STARTUP(desktop=DESKTOP), PROCESS()
            s.cb = ctypes.sizeof(s)
            block = ctypes.create_unicode_buffer(''.join(f'{k}={v}\0' for k, v in sorted(environment().items(), key=lambda x: x[0].upper())) + '\0')
            # below normal priority, no console, and it waits with its first step until it belongs to the job
            if not k32.CreateProcessW(line[0], ctypes.create_unicode_buffer(subprocess.list2cmdline(line)), None, None, False, 0x4000 | 0x400 | 0x8000000 | 0x4, block, core.pob_folder(), ctypes.byref(s), ctypes.byref(p)): raise ctypes.WinError(ctypes.get_last_error())
            if not k32.AssignProcessToJobObject(self.job, p.process):
                err = ctypes.get_last_error(); k32.TerminateProcess(p.process, 0); k32.CloseHandle(p.thread); k32.CloseHandle(p.process); raise ctypes.WinError(err)
            k32.ResumeThread(p.thread)
            k32.CloseHandle(p.thread)
            if self.process: k32.CloseHandle(self.process)
            self.process, self.pid = p.process, p.pid

        def end(self): k32.TerminateProcess(self.process, 0); k32.WaitForSingleObject(self.process, 5000)

        def cleanup(self):
            if self.process: k32.CloseHandle(self.process); self.process = None; self.pid = 0
else:
    def links(folder):
        """A folder that looks like Path of Building's own, with the timer in front: its settings, its login and its import file stay the real ones."""
        if os.path.isdir(folder): shutil.rmtree(folder)  # only links and one copy are in it
        os.makedirs(folder); real = core.pob_folder()
        for name in {*os.listdir(real), 'poe_api_response.json', 'Settings.xml'}:  # the last two may not be there yet, a link makes them in the right place
            os.symlink(os.path.join(real, name), os.path.join(folder, 'Launch_pob.lua' if name == 'Launch.lua' else name))
        if not os.path.lexists(os.path.join(folder, 'lua')): os.symlink(core.pob_lua(), os.path.join(folder, 'lua'))
        shutil.copyfile(TIMER, os.path.join(folder, 'Launch.lua'))
        return folder

    def keep(line):
        """The keeper. Its input is a pipe that only the starting program holds: when that one is gone, however it ended, the pipe closes."""
        signal.signal(signal.SIGTERM, lambda *_: None)  # it goes when its child has gone
        child = subprocess.Popen(line, stdin=subprocess.DEVNULL)

        def watch():
            sys.stdin.buffer.read(); os.killpg(0, signal.SIGTERM); time.sleep(4); os.killpg(0, signal.SIGKILL)
        threading.Thread(target=watch, daemon=True).start()
        return child.wait()

    class Hidden(Common):
        def running(self): return bool(self.process) and self.process.poll() is None

        def launch(self, line):
            env = dict(environment(), WINIT_UNIX_BACKEND='x11'); env.pop('WAYLAND_DISPLAY', None)
            with open(os.path.join(core.AUTO, 'timer.log'), 'w', encoding='utf-8') as log:
                self.process = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--keep', *line], cwd=links(os.path.join(core.DATA, 'timer')), env=env, stdout=log, stderr=log, stdin=subprocess.PIPE, start_new_session=True)
            self.pid = self.process.pid

        def end(self):
            for how in (signal.SIGTERM, signal.SIGKILL):
                try: os.killpg(self.pid, how)  # the virtual screen goes with it
                except ProcessLookupError: return
                with contextlib.suppress(subprocess.TimeoutExpired): self.process.wait(4); return

        def cleanup(self):
            if self.process and self.process.stdin:
                with contextlib.suppress(OSError): self.process.stdin.close()
            self.process = None; self.pid = 0


@contextlib.contextmanager
def borrowed(patience=90):
    """For a job outside the page. Gives a function: call it when Path of Building is needed, it says '' or why that does not work here. It uses the
    one of the page when that runs, otherwise one of its own that ends with the block."""
    mine, known = Hidden(), []

    def start():
        if why := why_not(): return why
        if not mine.running() and sync.status()['state'] not in ('off', 'manual'): return ''  # the page has one
        sync.display_is_open()
        end = time.time() + patience
        while not mine.start():
            if sync.status()['state'] not in ('off', 'manual'): return ''  # the one of the page was still starting
            if not at_work() or time.time() > end: return TAKEN
            time.sleep(.5)
        while mine.running() and time.time() < end:
            s = sync.status()
            if s['beat'] >= int(mine.since) and s['state'] not in ('off', 'manual'): return ''
            time.sleep(.25)
        said = sync.last_words(mine.since)
        return f"Path of Building does not answer without a window here{f' ({said})' if said else ''}"

    def once():
        if known[-1:] in ([], [TAKEN]): known.append(start())  # that one may have been closed since
        return known[-1]
    try: yield once
    finally: mine.stop(sync.ask_quit)


if __name__ == '__main__' and sys.argv[1:2] == ['--keep']: sys.exit(keep(sys.argv[2:]))

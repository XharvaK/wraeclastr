"""Path of Building without a window, for the automatic import. Only display/server.py uses it.

It is the real program with the player's own login and one timer more (pob_auto.lua). Opened by hand, Path of Building is not touched by any
of this.
  Windows: on a desktop of its own that no screen shows, so it has no window and no taskbar button and can never take the focus from the
           game. When the page ends, for whatever reason, Windows closes it too.
  Linux:   the native port (rusty-path-of-building) in a virtual screen (Xvfb), started from a folder of links to the real one. NOT TESTED
           on a real PC yet. When it does not answer, the page says so and imports go by hand.
"""
import glob, os, shutil, signal, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
import core  # noqa: E402

TIMER = os.path.join(HERE, 'pob_auto.lua')


def program():
    """The .exe in the folder of Path of Building."""
    return next(iter(sorted(glob.glob(core.pob_file('Path of Building*.exe')))), '')


def linux_command():
    """How to start the native port. The Flatpak keeps programs in a box of their own, so it cannot run the timer."""
    mine = [str(x) for x in core.settings()['pob']['start']]
    if mine: return mine if 'flatpak' not in mine[0] else []
    found = shutil.which('rusty-path-of-building')
    return [found, 'poe2'] if found else []


def why_not():
    """'' when the automatic import can run here, or what is missing."""
    if not os.path.exists(core.pob_file('Launch.lua')): return 'Path of Building is not set up yet'
    if core.WINDOWS: return '' if program() else 'the folder of Path of Building has no program in it, only its files'
    if not linux_command(): return 'the automatic import needs rusty-path-of-building as an ordinary program (the Flatpak cannot do it)'
    return '' if shutil.which('Xvfb') and shutil.which('xvfb-run') else 'the automatic import needs Xvfb (the package is called xvfb or xorg-server-xvfb)'


def environment(): return dict(os.environ, WRAECLASTR_AUTO=core.AUTO, WRAECLASTR_HIDDEN='1')


class Common:
    def stop(self, ask, wait=6):
        """ask() tells Path of Building to close by itself, which it does between two downloads. Only when it does not listen it is ended."""
        if not self.running(): return
        ask()
        end = time.time() + wait
        while self.running() and time.time() < end: time.sleep(0.2)
        if self.running(): self.end()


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
    k32.WaitForSingleObject.argtypes = [H, D]; k32.TerminateProcess.argtypes = [H, wintypes.UINT]; k32.CloseHandle.argtypes = [H]
    k32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wintypes.BOOL, D, ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(STARTUP), ctypes.POINTER(PROCESS)]
    u32.CreateDesktopW.restype = H; u32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, D, D, ctypes.c_void_p]

    class Hidden(Common):
        def __init__(self): self.process = self.desktop = self.job = None; self.pid = self.since = 0

        def running(self): return bool(self.process) and k32.WaitForSingleObject(self.process, 0) == 258  # still going

        def start(self):
            if self.running(): return
            self.desktop = self.desktop or u32.CreateDesktopW(DESKTOP, None, None, 0, 0x10000000, None)
            if not self.desktop: raise ctypes.WinError(ctypes.get_last_error())
            if not self.job:
                self.job, limits = k32.CreateJobObjectW(None, None), LIMITS(flags=0x2000)  # closing the job closes Path of Building
                if not k32.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)): raise ctypes.WinError(ctypes.get_last_error())
            s, p, exe = STARTUP(desktop=DESKTOP), PROCESS(), program()
            s.cb = ctypes.sizeof(s)
            line = ctypes.create_unicode_buffer(f'"{exe}" "{TIMER}"')
            block = ctypes.create_unicode_buffer(''.join(f'{k}={v}\0' for k, v in sorted(environment().items(), key=lambda x: x[0].upper())) + '\0')
            if not k32.CreateProcessW(exe, line, None, None, False, 0x4000 | 0x400, block, core.pob_folder(), ctypes.byref(s), ctypes.byref(p)): raise ctypes.WinError(ctypes.get_last_error())  # below normal priority
            k32.AssignProcessToJobObject(self.job, p.process)
            k32.CloseHandle(p.thread)
            if self.process: k32.CloseHandle(self.process)
            self.process, self.pid, self.since = p.process, p.pid, time.time()

        def end(self): k32.TerminateProcess(self.process, 0)
else:
    def links(folder):
        """A folder that looks like Path of Building's own, with the timer in front: its settings, its login and its import file stay the real ones."""
        if os.path.isdir(folder): shutil.rmtree(folder)  # only links and one copy are in it
        os.makedirs(folder); real = core.pob_folder()
        for name in {*os.listdir(real), 'poe_api_response.json', 'Settings.xml'}:  # the last two may not be there yet, a link makes them in the right place
            os.symlink(os.path.join(real, name), os.path.join(folder, 'Launch_pob.lua' if name == 'Launch.lua' else name))
        if not os.path.exists(os.path.join(folder, 'lua')): os.symlink(core.pob_lua(), os.path.join(folder, 'lua'))
        shutil.copyfile(TIMER, os.path.join(folder, 'Launch.lua'))
        return folder

    class Hidden(Common):
        def __init__(self): self.process = None; self.pid = self.since = 0

        def running(self): return bool(self.process) and self.process.poll() is None

        def start(self):
            if self.running(): return
            env = dict(environment(), WINIT_UNIX_BACKEND='x11'); env.pop('WAYLAND_DISPLAY', None)
            with open(os.path.join(core.AUTO, 'timer.log'), 'w', encoding='utf-8') as log:
                self.process = subprocess.Popen(['xvfb-run', '-a', '-s', '-screen 0 1280x720x24', *linux_command()], cwd=links(os.path.join(core.DATA, 'timer')), env=env, stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
            self.pid, self.since = self.process.pid, time.time()

        def end(self):
            try: os.killpg(self.process.pid, signal.SIGTERM)  # the virtual screen goes with it
            except ProcessLookupError: pass

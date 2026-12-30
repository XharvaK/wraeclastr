"""What the page needs from the PC it runs on: is the game open, where are the screens, how does a small window open without getting in the way
of the game. It looks at window titles and at the names of running programs, and takes one picture of the game when the player presses the key for
the bag. When the player wants it, it reads an item they copied in the game. It presses no key and clicks nothing.
"""
import glob, os, shutil, signal, subprocess, sys, time, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
import core  # noqa: E402

TITLE = 'Wraeclastr'
SMALL = (960, 540)  # the small window
BROWSER = os.path.join(core.AUTO, 'browser')  # its own settings, so nothing mixes with the player's browser


# ---------- what is running ----------

if core.WINDOWS:
    import ctypes
    from ctypes import wintypes

    _u32 = ctypes.windll.user32
    _u32.IsWindowVisible.argtypes = [wintypes.HWND]; _u32.IsWindowVisible.restype = wintypes.BOOL
    _u32.IsWindow.argtypes = [wintypes.HWND]; _u32.IsWindow.restype = wintypes.BOOL
    _u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]; _u32.GetWindowTextW.restype = ctypes.c_int
    _u32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]; _u32.GetClassNameW.restype = ctypes.c_int
    _u32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]; _u32.EnumWindows.restype = wintypes.BOOL
    _u32.GetForegroundWindow.argtypes = []; _u32.GetForegroundWindow.restype = wintypes.HWND
    _u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]; _u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _u32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]; _u32.AttachThreadInput.restype = wintypes.BOOL
    _u32.SetForegroundWindow.argtypes = [wintypes.HWND]; _u32.SetForegroundWindow.restype = wintypes.BOOL
    _u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]; _u32.GetWindowRect.restype = wintypes.BOOL
    _u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]; _u32.SetWindowPos.restype = wintypes.BOOL
    _u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]; _u32.PostMessageW.restype = wintypes.BOOL
    _u32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]; _u32.GetMonitorInfoW.restype = wintypes.BOOL
    _u32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), ctypes.c_void_p, wintypes.LPARAM]; _u32.EnumDisplayMonitors.restype = wintypes.BOOL
    ctypes.windll.kernel32.GetCurrentThreadId.argtypes = []; ctypes.windll.kernel32.GetCurrentThreadId.restype = wintypes.DWORD

    def windows():
        """[(handle, title, class)] of everything visible."""
        u, out = _u32, []
        kind = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HWND, wintypes.LPARAM)

        def each(h, _):
            if u.IsWindowVisible(wintypes.HWND(h)):
                t = ctypes.create_unicode_buffer(300); u.GetWindowTextW(wintypes.HWND(h), t, 300)
                k = ctypes.create_unicode_buffer(80); u.GetClassNameW(wintypes.HWND(h), k, 80)
                out.append((h, t.value, k.value))
            return 1
        u.EnumWindows(kind(each), 0)
        return out

    def game_open(): return any(title == 'Path of Exile 2' for _, title, _ in windows())

    class ENTRY(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD), ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD), ('parent', wintypes.DWORD),
                    ('base', wintypes.LONG), ('flags', wintypes.DWORD), ('name', wintypes.WCHAR * 260)]

    def running(exe):
        """The process numbers of a program, by its full path. On every desktop, with a window or without."""
        k, out, e = ctypes.WinDLL('kernel32', use_last_error=True), [], ENTRY(size=ctypes.sizeof(ENTRY)); same = lambda p: os.path.normcase(os.path.realpath(p))
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]; k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]; k.OpenProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]; k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(ENTRY)]
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        all_ = k.CreateToolhelp32Snapshot(2, 0)
        if all_ in (None, 0, ctypes.c_void_p(-1).value, wintypes.HANDLE(-1).value): return []
        more = k.Process32FirstW(all_, ctypes.byref(e))
        while more:
            if e.name.lower() == os.path.basename(exe).lower():
                h, path, n = k.OpenProcess(0x1000, False, e.pid), ctypes.create_unicode_buffer(1000), wintypes.DWORD(1000)
                secret = not h and ctypes.get_last_error() == 5  # started as administrator. It counts, to be on the safe side. Any other refusal is one that just ends
                known = h and k.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(n))
                if h: k.CloseHandle(h)
                if secret or known and same(path.value) == same(exe): out.append(e.pid)
            more = k.Process32NextW(all_, ctypes.byref(e))
        k.CloseHandle(all_)
        return out

    def our_window(): return next((h for h, title, kind in windows() if title.startswith(TITLE) and kind.startswith('Chrome_WidgetWin')), None)

    KEYS = {'home': 0x24, 'end': 0x23, 'pageup': 0x21, 'pagedown': 0x22, 'insert': 0x2D, 'pause': 0x13, 'scrolllock': 0x91, **{f'f{n}': 0x6F + n for n in range(1, 25)}}

    def game_in_front():
        """The handle of the game's window while the player is in it, otherwise None."""
        h = _u32.GetForegroundWindow(); t = ctypes.create_unicode_buffer(40)
        if h: _u32.GetWindowTextW(h, t, 40)
        return h if h and t.value == 'Path of Exile 2' else None

    def picture_of(h):
        """One picture of the window, in real pixels."""
        from PIL import ImageGrab
        _u32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]; _u32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        old = _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4)); box = wintypes.RECT()
        try:
            _u32.GetWindowRect(h, ctypes.byref(box))
            return ImageGrab.grab((box.left, box.top, box.right, box.bottom), all_screens=True).convert('RGB')
        finally:
            if old: _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))

    def on_key(name, stop, do):
        """Calls do(window) once for each press of that key by hand, and only while the game is in front: everywhere else the key does what it always did.
        Windows itself says when it was pressed. No other key is seen, and none is pressed."""
        code, mine, msg = KEYS.get(name.lower().replace(' ', '')), False, wintypes.MSG()
        if not code: raise ValueError(f'"{name}" is no key for this. These are: {", ".join(KEYS)}')
        try:
            while not stop.is_set():
                front = game_in_front()
                if bool(front) != mine:
                    if front: mine = bool(_u32.RegisterHotKey(None, 1, 0x4000, code))  # 0x4000: holding it down counts once
                    else: _u32.UnregisterHotKey(None, 1); mine = False
                while _u32.PeekMessageW(ctypes.byref(msg), None, 0x0312, 0x0312, 1):
                    if front: do(front)
                stop.wait(.15)
        finally:
            if mine: _u32.UnregisterHotKey(None, 1)

    def copied(stop, do):
        """Calls do(text) when the player copied an item with the game's own keys. The clipboard is only opened when it changed while the game was in front,
        so what is copied anywhere else is never read, and what is no item is dropped at once."""
        k = ctypes.windll.kernel32; k.GlobalLock.argtypes = [wintypes.HGLOBAL]; k.GlobalLock.restype = ctypes.c_void_p; k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
        _u32.GetClipboardSequenceNumber.restype = wintypes.DWORD; _u32.OpenClipboard.argtypes = [wintypes.HWND]; _u32.GetClipboardData.argtypes = [wintypes.UINT]; _u32.GetClipboardData.restype = wintypes.HANDLE
        was, front = _u32.GetClipboardSequenceNumber(), False
        while not stop.is_set():
            at, here = _u32.GetClipboardSequenceNumber(), bool(game_in_front())
            if at != was and here and front:
                stop.wait(.1)  # the game may still be writing
                if _u32.OpenClipboard(None):
                    try: h = _u32.GetClipboardData(13); p = k.GlobalLock(h) if h else None; text = ctypes.wstring_at(p) if p else ''; p and k.GlobalUnlock(h)
                    finally: _u32.CloseClipboard()
                    at = _u32.GetClipboardSequenceNumber()
                    if text.startswith('Item Class:'): do(text)
            was, front = at, here; stop.wait(.25)

else:
    def programs():
        """[(process number, command line)] of what this user runs."""
        out = []
        for d in glob.glob('/proc/[0-9]*'):
            try:
                with open(d + '/cmdline', 'rb') as f: line = f.read().replace(b'\0', b' ').decode(errors='replace')
                if line: out.append((int(d[6:]), line))
            except OSError: pass
        return out

    def game_open(): return any('PathOfExile' in line and '.exe' in line for _, line in programs())
    def our_window(): return any(BROWSER in line for _, line in programs())


def open_link(url):
    """In the browser the player always uses, where they are signed in."""
    if core.WINDOWS: os.startfile(url)
    else: subprocess.Popen(['xdg-open', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


# ---------- the window ----------

def browser():
    """A browser that can show one page without tabs or address bar: Edge, Chrome, Chromium or Brave."""
    if core.WINDOWS:
        for base in ('%ProgramFiles(x86)%', '%ProgramFiles%', '%LocalAppData%'):
            for p in (r'Microsoft\Edge\Application\msedge.exe', r'Google\Chrome\Application\chrome.exe', r'BraveSoftware\Brave-Browser\Application\brave.exe', r'Chromium\Application\chrome.exe'):
                if os.path.exists(f := os.path.join(os.path.expandvars(base), p)): return f
        return ''
    return next((f for n in ('chromium', 'chromium-browser', 'google-chrome-stable', 'google-chrome', 'brave-browser', 'brave', 'microsoft-edge-stable', 'microsoft-edge') if (f := shutil.which(n))), '')


def monitors():
    """[(left, top, right, bottom, is it the main one)] in real pixels. On Linux as xrandr tells it, [] when it cannot."""
    if not core.WINDOWS:
        import re
        try: text = subprocess.run(['xrandr', '--query'], capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired): return []
        return [(int(x), int(y), int(x) + int(w), int(y) + int(h), bool(main)) for main, w, h, x, y in re.findall(r'(?m)^\S+ connected (primary )?(\d+)x(\d+)\+(\d+)\+(\d+)', text)]

    class INFO(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('full', wintypes.RECT), ('work', wintypes.RECT), ('flags', wintypes.DWORD)]
    out = []
    kind = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def each(h, *_):
        i = INFO(); i.size = ctypes.sizeof(INFO)
        ctypes.windll.user32.GetMonitorInfoW(wintypes.HMONITOR(h), ctypes.byref(i))
        out.append((i.full.left, i.full.top, i.full.right, i.full.bottom, bool(i.flags & 1)))
        return 1
    ctypes.windll.user32.EnumDisplayMonitors(None, None, kind(each), 0)
    return out


def place(mode, screens):
    """(left, top, right, bottom, full screen?) for the page. Full only on a screen that is not the main one, because the game is there."""
    others = sorted((m for m in screens if not m[4]), key=lambda m: m[1])
    if mode == 'full' and others: return (*others[0][:4], True)
    l, t, r, b, _ = next((m for m in screens if m[4]), screens[0] if screens else (0, 0, 1920, 1080, True))
    w, h = min(SMALL[0], r - l), min(SMALL[1], b - t)
    return r - w - 24, b - h - 72, r - 24, b - 72, False


EXTRAS = ('component_crx_cache', 'extensions_crx_cache', 'ProvenanceData', 'ProvenanceDataTensors', 'Edge Wallet', 'Edge Shopping', 'Edge Entity Extraction', 'EdgeLanguageDetectionModel', 'Speech Recognition', 'Edge Sidebar')


def tidy():
    """Edge downloads shopping, wallet and picture models into every folder of its own, 400 MB of them. This window shows one page and needs none."""
    for name in EXTRAS: shutil.rmtree(os.path.join(BROWSER, name), ignore_errors=True)


def open_window(url, mode, log=print):
    """The page in a window without tabs. The game keeps the focus: the small window goes behind everything else, the big one to its own screen."""
    exe = browser()
    if not exe:
        log('no Edge, Chrome or Chromium here, so the page opens in the normal browser'); webbrowser.open(url); return
    if core.WINDOWS:
        try: ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError): pass
    l, t, r, b, full = place(mode, monitors())
    before = ctypes.windll.user32.GetForegroundWindow() if core.WINDOWS else None
    if not our_window(): tidy()
    subprocess.Popen([exe, f'--app={url}', f'--user-data-dir={BROWSER}', f'--window-position={l},{t}', f'--window-size={1280 if full else r - l},{720 if full else b - t}', *(['--start-fullscreen'] if full else []),
                      '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-component-update', '--autoplay-policy=no-user-gesture-required',  # the sound for something new, without a click first
                      '--disable-features=msEdgeSidebarV2,Translate', '--hide-crash-restore-bubble'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **({} if core.WINDOWS else dict(start_new_session=True)))
    if core.WINDOWS: _settle(before, (l, t, r, b), full, log)


def _settle(before, want, full, log):
    u = ctypes.windll.user32
    for _ in range(80):
        time.sleep(0.25)
        if h := our_window(): break
    else: return log('the window did not appear')
    _give_back(before, h)
    l, t, r, b = want; handle, box = wintypes.HWND(h), wintypes.RECT()
    if not full: u.SetWindowPos(handle, wintypes.HWND(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # to the very back, same place and size, not activated
    time.sleep(1)
    _give_back(before, h)  # going full screen can take it a second time
    u.GetWindowRect(handle, ctypes.byref(box))
    if (box.left, box.top, box.right, box.bottom) != want: u.SetWindowPos(handle, None if full else wintypes.HWND(1), l, t, r - l, b - t, 0x0004 | 0x0010)  # opened on another screen or wrong size: move it over
    log(f"the page is on {l},{t} to {r},{b}{', full screen' if full else ''}")


def _give_back(before, h):
    """The focus goes back to what the player was in when our window took it. No key is pressed, nothing is clicked."""
    u = ctypes.windll.user32
    if not before or before == h or u.GetForegroundWindow() != h or not u.IsWindow(wintypes.HWND(before)): return
    me, its = ctypes.windll.kernel32.GetCurrentThreadId(), u.GetWindowThreadProcessId(wintypes.HWND(h), None)
    u.AttachThreadInput(me, its, True)
    try: u.SetForegroundWindow(wintypes.HWND(before))
    finally: u.AttachThreadInput(me, its, False)


def close_window():
    """Only our own page, by asking it to close."""
    if core.WINDOWS:
        if h := our_window(): ctypes.windll.user32.PostMessageW(wintypes.HWND(h), 0x0010, 0, 0)
        return
    for pid, line in programs():
        if BROWSER in line:
            try: os.kill(pid, signal.SIGTERM)
            except OSError: pass


def lan_address():
    """The address of this PC on the home network. Nothing is sent: the system only says which way it would go."""
    import socket
    for target in (('1.1.1.1', 80), ('192.168.1.1', 9)):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try: s.connect(target); return s.getsockname()[0]
            except OSError: continue
    return ''

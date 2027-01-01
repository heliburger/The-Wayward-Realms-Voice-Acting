"""The few Windows calls we need, such as keys that work while the game is in front."""
import ctypes
import sys
import threading
import time

IS_WIN = sys.platform == "win32"
if IS_WIN:
    from ctypes import wintypes as w
    u = ctypes.windll.user32
    u.RegisterHotKey.argtypes = [w.HWND, ctypes.c_int, w.UINT, w.UINT]


def sharp_pixels():
    """Real screen pixels, so the writing is sharp when Windows scaling is on."""
    if IS_WIN:
        try:
            u.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            if u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                return
        except AttributeError:
            pass
        u.SetProcessDPIAware()


def hotkeys(keys, failed):
    """keys: {virtual key code: function}, all pressed together with Ctrl."""
    if not IS_WIN:
        return

    def loop():
        for i, vk in enumerate(keys, 1):
            if not u.RegisterHotKey(None, i, 0x0002 | 0x4000, vk):
                failed(vk)
        acts, msg = list(keys.values()), w.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:
                acts[msg.wParam - 1]()
    threading.Thread(target=loop, daemon=True).start()


GAME = "WaywardRealms.exe"


def game_running():
    """Is the game open? None when Windows won't say."""
    class Entry(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("a", w.DWORD), ("pid", w.DWORD), ("b", ctypes.c_size_t), ("c", w.DWORD),
                    ("d", w.DWORD), ("e", w.DWORD), ("f", w.LONG), ("g", w.DWORD), ("name", w.WCHAR * 260)]
    k = ctypes.WinDLL("kernel32")
    k.CreateToolhelp32Snapshot.restype, k.CreateToolhelp32Snapshot.argtypes = w.HANDLE, [w.DWORD, w.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(Entry)]
    k.CloseHandle.argtypes = [w.HANDLE]
    shot = k.CreateToolhelp32Snapshot(2, 0)
    if shot in (None, ctypes.c_void_p(-1).value):
        return None
    try:
        e = Entry(size=ctypes.sizeof(Entry))
        more = k.Process32FirstW(shot, ctypes.byref(e))
        if not more:
            return None
        while more:
            if e.name.lower() == GAME.lower():
                return True
            more = k.Process32NextW(shot, ctypes.byref(e))
        return False
    finally:
        k.CloseHandle(shot)


def when_game_closes(then, opened_by_game=False, running=None, wait=1.5):
    """Calls 'then' once the game has closed, however it closed and whoever opened the reader.
    Before the game has been seen it just waits."""
    if not IS_WIN and running is None:
        return
    running = running or game_running

    def watch():
        seen, missed = opened_by_game, 0
        while missed < 2:
            time.sleep(wait)
            now = running()
            if now:
                seen, missed = True, 0
            elif now is False and seen:
                missed += 1
        then()
    threading.Thread(target=watch, daemon=True).start()

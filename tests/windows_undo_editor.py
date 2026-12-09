"""Open a disposable editor with two real Unicode Win32 Edit controls."""

import ctypes
from ctypes import wintypes
import sys


def main():
    if sys.platform != "win32":
        raise SystemExit("Run this fixture in an interactive Windows session.")
    user = ctypes.WinDLL("user32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel.GetModuleHandleW.restype = wintypes.HMODULE
    user.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    ]
    user.CreateWindowExW.restype = wintypes.HWND
    for function in (user.IsWindow, user.SetFocus):
        function.argtypes = [wintypes.HWND]
    user.SetFocus.restype = wintypes.HWND
    user.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    user.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user.DispatchMessageW.restype = wintypes.LPARAM
    instance = kernel.GetModuleHandleW(None)
    frame = user.CreateWindowExW(0, "Static", "Prompt Optimizer 2.2 · Disposable undo editor",
                                 0x10CF0000, 120, 120, 680, 290, None, None, instance, None)
    if not frame:
        raise ctypes.WinError(ctypes.get_last_error())
    editors = []
    for index, sample in enumerate((
            "Review the sample release notes · 🧪 发布说明. Keep JSON and version v2.2.",
            "Second control for the focus and selection refusal checks.")):
        editor = user.CreateWindowExW(0x200, "Edit", sample, 0x50211044, 18, 15+index*107, 620, 95,
                                      frame, 1001+index, instance, None)
        if not editor:
            raise ctypes.WinError(ctypes.get_last_error())
        editors.append(editor)
    user.SetFocus(editors[0])
    message = wintypes.MSG()
    while user.IsWindow(frame) and user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        user.TranslateMessage(ctypes.byref(message))
        user.DispatchMessageW(ctypes.byref(message))


if __name__ == "__main__":
    main()
